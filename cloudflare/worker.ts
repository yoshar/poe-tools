// Runs the app (the repository's Dockerfile) on Cloudflare: starts its container when someone visits, passes requests on,
// and does on a schedule what the app's own timers do elsewhere. See docs/hosting.md.
import { DurableObject } from "cloudflare:workers";

interface Env {
  APP: DurableObjectNamespace<App>;
  BACKUPS: R2Bucket;
  LOCATION: DurableObjectLocationHint;
  DATABASE_URL: string;
  SECRET_KEY: string;
  ADMIN_PASSWORD: string;
  REFRESH_TOKEN: string;
}

const PORT = 8000;
const STOP_AFTER_MS = 10 * 60 * 1000; // without a request
const START_ATTEMPTS = 300; // 200 ms apart
const BACKUP_CRON = "10 9 * * *"; // the same text as in wrangler.jsonc
const KEEP_BACKUPS_DAYS = 30;
// CPU is billed only while it works, memory for as long as the app runs.
const SIZE = { vcpu: 1, memoryMib: 1024, diskMb: 4000 };

// One copy only: it holds the login limit and the refresh lock in memory.
export class App extends DurableObject<Env> {
  private starting?: Promise<void>;
  private watching = false;

  constructor(ctx: DurableObjectState, env: Env) {
    super(ctx, env);
    if (ctx.container?.running) {
      void ctx.blockConcurrencyWhile(() => this.afterDeploy());
    }
  }

  /** This object restarts on a deploy while its container keeps running, maybe with the old image. */
  private async afterDeploy(): Promise<void> {
    const container = this.ctx.container!;
    const image = (await container.inspect())?.image;
    if (image && image !== container.images.app) {
      await container.destroy();
    } else if (container.running) {
      await container.setInactivityTimeout(STOP_AFTER_MS);
      this.watch();
    }
  }

  async fetch(request: Request): Promise<Response> {
    await this.ready();
    const url = new URL(request.url);
    url.protocol = "http:";
    url.host = "app";
    return this.ctx.container!.getTcpPort(PORT).fetch(new Request(url, request), { redirect: "manual" });
  }

  async refresh(): Promise<void> {
    const response = await this.internal("/internal/refresh", "POST");
    await response.body?.cancel();
  }

  async backup(): Promise<void> {
    const day = 24 * 60 * 60 * 1000;
    const response = await this.internal("/internal/backup", "GET");
    await this.env.BACKUPS.put(`poe-tools-${new Date().toISOString().slice(0, 10)}.dump`, response.body);
    const { objects } = await this.env.BACKUPS.list({ prefix: "poe-tools-" });
    const old = objects.filter((o) => o.uploaded.getTime() < Date.now() - KEEP_BACKUPS_DAYS * day);
    if (old.length) await this.env.BACKUPS.delete(old.map((o) => o.key));
  }

  private async internal(path: string, method: string): Promise<Response> {
    await this.ready();
    const response = await this.ctx.container!.getTcpPort(PORT).fetch(`http://app${path}`, {
      method,
      headers: { Authorization: `Bearer ${this.env.REFRESH_TOKEN}` },
    });
    if (!response.ok) throw new Error(`${path} answered ${response.status}: ${await response.text()}`);
    return response;
  }

  private ready(): Promise<void> {
    // Requests that arrive during a start share it; a failed one is tried again by the next request.
    this.starting ??= this.start().finally(() => (this.starting = undefined));
    return this.starting;
  }

  private async start(): Promise<void> {
    const container = this.ctx.container!;
    if (container.running && this.watching) return;
    if (!container.running) {
      container.start({
        image: container.images.app,
        instance: SIZE,
        enableInternet: true, // for the database and the price sources
        env: {
          DATABASE_URL: this.env.DATABASE_URL,
          SECRET_KEY: this.env.SECRET_KEY,
          ADMIN_PASSWORD: this.env.ADMIN_PASSWORD,
          REFRESH_TOKEN: this.env.REFRESH_TOKEN,
          RUN_SCHEDULER: "false",
          CLIENT_IP_HEADER: "CF-Connecting-IP",
        },
      });
    }
    await container.setInactivityTimeout(STOP_AFTER_MS);
    for (let i = 0; i < START_ATTEMPTS && container.running; i++) {
      try {
        const response = await container.getTcpPort(PORT).fetch("http://app/healthz", { signal: AbortSignal.timeout(1000) });
        await response.body?.cancel();
        if (response.ok) {
          this.watch();
          return;
        }
      } catch {
        // Not listening yet.
      }
      await scheduler.wait(200);
    }
    throw new Error("The app didn't start; its log says why");
  }

  /** Notice when the container stops, so the next request starts it again. */
  private watch(): void {
    if (this.watching) return;
    this.watching = true;
    this.ctx.container!.monitor()
      .catch((error: unknown) => console.error("The app stopped:", error))
      .finally(() => (this.watching = false));
  }
}

const app = (env: Env) => env.APP.getByName("app", { locationHint: env.LOCATION });

export default {
  async fetch(request, env): Promise<Response> {
    const path = new URL(request.url).pathname.toLowerCase();
    if (path.startsWith("/internal")) return new Response("Not found", { status: 404 }); // the schedule below only
    try {
      return await app(env).fetch(request);
    } catch (error) {
      console.error(error);
      return new Response("PoE Tools is starting up. Try again in a minute.", { status: 503, headers: { "Retry-After": "30" } });
    }
  },

  async scheduled(controller, env): Promise<void> {
    if (controller.cron === BACKUP_CRON) await app(env).backup();
    else await app(env).refresh();
  },
} satisfies ExportedHandler<Env>;
