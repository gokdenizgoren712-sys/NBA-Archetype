// Motorun (seasonSim/playoffBracket/seasonRun/lineupDraft) ürettiği İngilizce görünür metinleri
// render anında sözlük anahtarına eşler — hesap mantığına dokunmadan. Bilinmeyen metin olduğu gibi döner.
const EXACT = {
  "First Round": "gm.eng.r1", "Conf. Semifinals": "gm.eng.semi", "Conf. Finals": "gm.eng.cf", "NBA Finals": "gm.eng.f",
  "NBA CHAMPIONS": "gm.eng.res.champ", "Lost in the NBA Finals": "gm.eng.res.finals",
  "Lost in the Conference Finals": "gm.eng.res.cf", "Lost in the Conference Semifinals": "gm.eng.res.semi",
  "Lost in the First Round": "gm.eng.res.r1", "Missed the Playoffs": "gm.eng.res.missed",
  "League MVP": "gm.eng.lg.mvp", "All-NBA": "gm.eng.lg.allnba", "Defensive POY": "gm.eng.lg.dpoy", "Sixth Man of the Year": "gm.eng.lg.sixth",
  "Balanced bench (G+F+C) +0.8": "gm.eng.n.balanced",
  "Couldn't build the rest of the league (network error) — opponent strength fell back to the old win-rate estimate, and the league/playoff sections below won't appear. Try again.": "gm.eng.w.net",
  "Could not load teams for this season.": "gm.eng.e.teams", "Could not load that team's schedule.": "gm.eng.e.sched",
  "Loading players...": "gm.eng.s.loading", "Tier hunt exhausted — wildcard round: anyone is pickable": "gm.eng.s.exhausted",
  "API error": "gm.eng.s.api", "Loading teams...": "gm.eng.s.teams", "No data, re-spinning...": "gm.eng.s.nodata",
};
// [regex, anahtar, yakalama grubu adları]
const PATTERNS = [
  [/^(?:[🏅🌟⭐🛡🔥🏆] )?League MVP — (.+)$/, "gm.eng.aw.mvp", ["name"]],
  [/^(?:[🏅🌟⭐🛡🔥🏆] )?All-NBA — (.+)$/, "gm.eng.aw.allnba", ["name"]],
  [/^(?:[🏅🌟⭐🛡🔥🏆] )?All-Star — (.+)$/, "gm.eng.aw.allstar", ["name"]],
  [/^(?:[🏅🌟⭐🛡🔥🏆] )?Defensive POY — (.+)$/, "gm.eng.aw.dpoy", ["name"]],
  [/^(?:[🏅🌟⭐🛡🔥🏆] )?Sixth Man of the Year — (.+)$/, "gm.eng.aw.sixth", ["name"]],
  [/^(?:[🏅🌟⭐🛡🔥🏆] )?Finals MVP — (.+)$/, "gm.eng.aw.fmvp", ["name"]],
  [/^MVP pedigree \+([\d.]+)$/, "gm.eng.n.mvp", ["v"]],
  [/^DPOY defense \+([\d.]+)$/, "gm.eng.n.dpoy", ["v"]],
  [/^Championship DNA \+([\d.]+) \(playoffs\)$/, "gm.eng.n.dna", ["v"]],
  [/^Finals MVP gene \+([\d.]+) \(Finals only\)$/, "gm.eng.n.fmvp", ["v"]],
  [/^Dynamic Duo: (.+) \+ (.+) \+1\.2$/, "gm.eng.n.duo", ["a", "b"]],
  [/^Only (\d+) of (\d+) teams built successfully for (\S+) — the league\/bracket below may be incomplete\.$/, "gm.eng.w.few_s", ["built", "exp", "season"]],
  [/^Only (\d+) of (\d+) teams built successfully — the league, awards, and playoff bracket below may be incomplete\. Try "Run It Back" to rebuild\.$/, "gm.eng.w.few", ["built", "exp"]],
  [/^No more real (.+) seasons after this one — replaying (\S+) with your aged roster\.$/, "gm.eng.w.noseason", ["era", "season"]],
  [/^Couldn't advance to a new real season — replayed (\S+) again instead\.$/, "gm.eng.w.adv", ["season"]],
  [/^Not enough (\w+) Conference teams built to run the playoffs \((\d+) of (\d+) needed\) — try "Run It Back" to rebuild the league\.$/, "gm.eng.po_short", ["conf", "have", "need"]],
  [/^No open-tier players on this roster — respinning \((\d+)\)\.\.\.$/, "gm.eng.s.respin", ["n"]],
];

export function tEngine(t, s) {
  if (typeof s !== "string") return s;
  if (EXACT[s]) return t(EXACT[s]);
  for (const [re, key, names] of PATTERNS) {
    const m = s.match(re);
    if (m) {
      const vars = {};
      names.forEach((n, i) => { vars[n] = m[i + 1]; });
      if (vars.era) { // "Parity Era" gibi motor etiketi → dönem adı
        const id = Object.entries(ERA_LABEL_ID).find(([lab]) => lab === vars.era)?.[1];
        if (id) vars.era = t(`gm.era.${id}.label`);
      }
      return t(key, vars);
    }
  }
  return s;
}
const ERA_LABEL_ID = {
  "Magic vs Bird Era": "magic_bird", "Jordan Era": "jordan", "Dead Ball Era": "dead_ball",
  "Super Team Era": "proto", "Small Ball Era": "small_ball", "Parity Era": "parity",
};
