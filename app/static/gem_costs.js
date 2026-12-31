// Gem Corruption's market list with the visitor's own Vaal Orb and temple costs, worked out in the browser so that typing
// a cost never makes the server go through every gem again. The same sums as evaluate() in app/tools/gems.py, which
// tests/test_gem_costs.py compares this with.
globalThis.GemCosts = (function () {
  const MIN_TARGET_SHARE = 0.05, UNRELIABLE_SHARE = 0.25; // as in gems.py
  const sum = (list, f) => list.reduce((total, x) => total + f(x), 0);

  /** `gem` from /api/tools/gem-corruption, for these costs. Neither cost changes which start level is best. */
  function apply(gem, vaalOrb, lens) {
    const base = gem.input_cost + vaalOrb;
    // [chance, sells for, average value after the lens, unreliable part of each of those two]
    const paths = gem.paths;
    const revenue = sum(paths, ([p, value]) => p * value);
    const profit = revenue - base;
    const variance = sum(paths, ([p, value]) => p * (value - revenue) ** 2);
    const single = {
      cost: base, revenue, profit, roi: base ? profit / base : null,
      chance_of_profit: sum(paths, ([p, value]) => (value > base ? p : 0)),
      tries_to_average_out: profit > 0 ? Math.max(1, Math.round(variance / profit ** 2)) : null,
    };

    const useLens = ([, value, after]) => after - lens - value > 0;
    const cost = base + sum(paths, (x) => (useLens(x) ? x[0] * lens : 0));
    const smartRevenue = sum(paths, (x) => x[0] * (useLens(x) ? x[2] : x[1]));
    const smart = { cost, revenue: smartRevenue, profit: smartRevenue - cost, roi: cost ? (smartRevenue - cost) / cost : null };
    const weak = sum(paths, (x) => x[0] * (useLens(x) ? x[4] : x[3]));
    const lensWeakShare = smartRevenue ? weak / smartRevenue : 1;

    const gain = (o) => o.chance * (o.chaos - base);
    const wins = gem.results.filter((o) => o.chaos > base).sort((a, b) => gain(b) - gain(a));
    const total = sum(wins, gain);
    return {
      ...gem, single, smart, lens_weak_share: lensWeakShare,
      lens_unreliable: lensWeakShare > UNRELIABLE_SHARE || gem.warnings.length > 0,
      targets: wins.filter((o) => gain(o) >= MIN_TARGET_SHARE * total),
    };
  }

  return { apply };
})();
