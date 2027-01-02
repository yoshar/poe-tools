// Runs the app (the repository's Dockerfile) on Cloudflare: starts its container when someone visits, passes requests on,
// and does on a schedule what the app's own timers do elsewhere. See docs/hosting.md.
import { DurableObject, WorkerEntrypoint } from "cloudflare:workers";

interface Env {
  APP: DurableObjectNamespace<App>;
  DB: D1Database;
  LOCATION: DurableObjectLocationHint;
  SECRET_KEY: string;
  ADMIN_PASSWORD: string;
  REFRESH_TOKEN: string;
}

declare global {
  namespace Cloudflare {
    interface GlobalProps {
      mainModule: typeof import("./worker"); // so that ctx.exports knows Database
    }
  }
}

const PORT = 8000;
const STOP_AFTER_MS = 10 * 60 * 1000; // without a request
const START_ATTEMPTS = 300; // 200 ms apart
const DATABASE_HOST = "d1.internal"; // made up: only the container can use it, and it leads to Database below
// CPU is billed only while it works, memory for as long as the app runs.
const SIZE = { vcpu: 1, memoryMib: 1024, diskMb: 4000 };

interface Statement {
  sql: string;
  params: (string | number | null)[];
}

/** Runs the app's SQL on D1. The other half is app/d1.py. Not reachable from outside: only the container's requests get here. */
export class Database extends WorkerEntrypoint<Env> {
  async fetch(request: Request): Promise<Response> {
    try {
      const statements = (await request.json<Statement[]>()).map(({ sql, params }) => this.env.DB.prepare(sql).bind(...params));
      if (new URL(request.url).pathname === "/read") {
        return Response.json(await statements[0].raw({ columnNames: true })); // the first row has the column names
      }
      await this.env.DB.batch(statements); // all or nothing
      return Response.json([]);
    } catch (error) {
      console.error("D1:", error);
      return new Response(String(error), { status: 500 });
    }
  }
}

// One copy only: it numbers new rows, and holds the login limit and the refresh lock in memory.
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
      await this.connectDatabase();
      await container.setInactivityTimeout(STOP_AFTER_MS);
      this.watch();
    }
  }

  private async connectDatabase(): Promise<void> {
    await this.ctx.container!.interceptOutboundHttp(DATABASE_HOST, this.ctx.exports.Database);
  }

  async fetch(request: Request): Promise<Response> {
    await this.ready();
    const url = new URL(request.url);
    url.protocol = "http:";
    url.host = "app";
    return this.ctx.container!.getTcpPort(PORT).fetch(new Request(url, request), { redirect: "manual" });
  }

  async refresh(): Promise<void> {
    await this.ready();
    const response = await this.ctx.container!.getTcpPort(PORT).fetch("http://app/internal/refresh", {
      method: "POST",
      headers: { Authorization: `Bearer ${this.env.REFRESH_TOKEN}` },
    });
    if (!response.ok) throw new Error(`The refresh answered ${response.status}: ${await response.text()}`);
    await response.body?.cancel();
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
      await this.connectDatabase();
      container.start({
        image: container.images.app,
        instance: SIZE,
        enableInternet: true, // for the price sources
        env: {
          DATABASE_URL: `sqlite+d1://${DATABASE_HOST}`,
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

  async scheduled(_controller, env): Promise<void> {
    await app(env).refresh();
  },
} satisfies ExportedHandler<Env>;
