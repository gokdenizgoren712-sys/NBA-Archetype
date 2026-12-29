import { useState, useEffect, useRef, useCallback } from "react";
import { api } from "../api";
import { SEO } from "../hooks/useSEO";
import PlayerCard from "../components/PlayerCard";
import { SkeletonGrid, EmptyState, ErrorState } from "../components/states/States";
import {
  ListingPage, FilterGroup, UnderSelect, UnderSearch, PillSet, FacetList,
  ListingHero, LoadMore, CardGrid,
} from "../components/listing/Listing";
import { ARCHETYPE_COLOR, archetypeArt } from "../constants/archetypeColors";
import { TIER_COLOR, PROSPECT_TIERS } from "../constants/prospectTiers";
import { useLang } from "../contexts/LanguageContext";
import En from "../components/En";

// G League / NCAA / EuroLeague listeleri (handoff 11c / 17b) — önceden üç
// neredeyse aynı dosyaydı (GLeague.jsx, NCAAPage.jsx, EuroLeaguePage.jsx);
// artık tek bileşen + lig yapılandırması, o üç dosya ince sarmalayıcı.
// Players (3b) kalıbı: filtre kolonu, arketip sayıları, "Load more"; lige
// özgü olan prospect şeridi (grade · tier · floor–ceiling) kartın altında.

const ALL_CORE = ["Engine","Ecosystem","Hub","Connector","Creator","Anchor","Spacer","Finisher","Force","Initiator","Stopper","Rim Runner"];
const POSITIONS = [["", ""], ["PG","PG"], ["SG","SG"], ["SF","SF"], ["PF","PF"], ["C","C"]];
const PAGE = 24;

export const LEAGUES = {
  gleague: {
    name: "G League", accent: "var(--lg-gleague)", cardLeague: "G-Lg",
    path: "/basketball/gleague",
    seasons: () => api.gleagueSeasons(), players: (p) => api.gleaguePlayers(p),
    group: { key: "teams", param: "team" },
    // Initiator yok — optik takip verisi gelmiyor (bkz. score_compat.py LEAGUE_EXCLUDED_NOUNS)
    excluded: ["Initiator"], defaultSort: "prospect_grade", fetchCmd: "python src/fetch_gleague.py",
  },
  ncaa: {
    name: "NCAA", accent: "var(--lg-ncaa)", cardLeague: "NCAA",
    path: "/basketball/ncaa",
    seasons: () => api.ncaaSeasons(), players: (p) => api.ncaaPlayers(p),
    group: { key: "conferences", param: "conference" },
    excluded: ["Initiator"], defaultSort: "prospect_grade", fetchCmd: "python src/fetch_ncaa.py",
  },
  euroleague: {
    name: "EuroLeague", accent: "var(--lg-euroleague)", cardLeague: "EUR",
    path: "/basketball/euroleague",
    // Prospect notu yalnızca U21 oyunculara veriliyor (prospect.py max_age=20) —
    // bu yüzden varsayılan sıralama Overall, başlık "prospects" değil.
    seasons: () => api.euroleagueSeasons(), players: (p) => api.euroleaguePlayers(p),
    group: { key: "teams", param: "team" },
    excluded: [], defaultSort: "overall_score", fetchCmd: "python src/fetch_euroleague.py",
  },
};

function ProspectStrip({ p, accent }) {
  const { t } = useLang();
  if (p.prospect_grade == null) return null;
  const c = TIER_COLOR[p.prospect_tier] || accent;
  const floor = Math.max(0, Math.min(100, p.prospect_floor ?? 0));
  const ceil = Math.max(floor, Math.min(100, p.prospect_ceiling ?? floor));
  return (
    <div className="pa-prospect" style={{ "--c": c, "--lg": accent }}>
      <div className="top">
        <span className="grade">{Math.round(p.prospect_grade)}</span>
        <div className="tier">
          <b>{p.prospect_tier ? t(`tier.${p.prospect_tier}`) : t("league.prospect")}</b>
          <span>{p.AGE != null ? t("league.prospect_grade_age", { age: Math.round(p.AGE) }) : t("league.prospect_grade")}</span>
        </div>
      </div>
      <div className="range"><span>{t("league.floor", { n: Math.round(floor) })}</span><span>{t("league.ceiling", { n: Math.round(ceil) })}</span></div>
      <div className="bar"><i style={{ left: `${floor}%`, right: `${100 - ceil}%` }} /></div>
    </div>
  );
}

export default function LeaguePlayers({ league }) {
  const { t, fmtNumber } = useLang();
  const L = LEAGUES[league];
  const core = ALL_CORE.filter(n => !L.excluded.includes(n));

  const [seasons, setSeasons] = useState(["2025-26"]);
  const [season, setSeason]   = useState("2025-26");
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [group, setGroup]   = useState("");
  const [pos, setPos]       = useState("");
  const [arch, setArch]     = useState("");
  const [tier, setTier]     = useState("");
  const [minGp, setMinGp]   = useState("");
  const [maxAge, setMaxAge] = useState("");
  const [sortBy, setSortBy] = useState(L.defaultSort);

  const [players, setPlayers] = useState([]);
  const [meta, setMeta]       = useState({ total: 0, pool: 0, arch_counts: {}, arch_total: 0, groups: [] });
  const [loading, setLoading] = useState(true);
  const [more, setMore]       = useState(false);
  const [error, setError]     = useState(false);
  const [noData, setNoData]   = useState(false);
  const debounceRef = useRef(null);
  const reqRef = useRef(0);

  useEffect(() => {
    // Sezon listesi en yeni önce gelir; sayfa en yeni sezonla açılsın (eskiden 2025-26'da kalıyordu)
    L.seasons().then(d => {
      if (!d.seasons?.length) return;
      setSeasons(d.seasons);
      setSeason(d.seasons[0]);
    }).catch(() => {});
  }, [L]);

  const fetchPage = useCallback((offset) => {
    const p = { season, limit: PAGE, offset, sort_by: sortBy };
    if (search) p.search = search;
    if (group)  p[L.group.param] = group;
    if (pos)    p.position = pos;
    if (arch)   p.arch = arch;
    if (tier)   p.tier = tier;
    if (minGp)  p.min_gp = minGp;
    if (maxAge) p.max_age = maxAge;
    return L.players(p);
  }, [L, season, search, group, pos, arch, tier, minGp, maxAge, sortBy]);

  const load = useCallback(async () => {
    const id = ++reqRef.current;
    setLoading(true); setError(false);
    try {
      const d = await fetchPage(0);
      if (id !== reqRef.current) return;
      if (d.coming_soon || (!d.total && d.message)) { setNoData(true); setPlayers([]); }
      else {
        setNoData(false);
        setPlayers(d.players || []);
        setMeta({ total: d.total || 0, pool: d.pool || 0, arch_counts: d.arch_counts || {},
                  arch_total: d.arch_total ?? d.total ?? 0, groups: d[L.group.key] || [] });
      }
    } catch {
      if (id === reqRef.current) setError(true);
    }
    if (id === reqRef.current) setLoading(false);
  }, [fetchPage, L]);

  useEffect(() => { load(); }, [load]);

  const loadMore = async () => {
    const id = reqRef.current;
    setMore(true);
    try {
      const d = await fetchPage(players.length);
      if (id === reqRef.current) setPlayers(prev => [...prev, ...(d.players || [])]);
    } catch { /* düğme tekrar denenebilir kalır */ }
    setMore(false);
  };

  const onSearch = (v) => {
    setSearchInput(v);
    clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(() => setSearch(v), 300);
  };
  const clearFilters = () => {
    setSearch(""); setSearchInput(""); setGroup(""); setPos(""); setArch(""); setTier(""); setMinGp(""); setMaxAge("");
  };
  const filterCount = [group, pos, arch, tier, minGp, maxAge].filter(Boolean).length;

  const tint = arch ? ARCHETYPE_COLOR[arch] : L.accent;
  const facets = core.map(n => ({ key: n, name: <En>{n}</En>, color: ARCHETYPE_COLOR[n], count: meta.arch_counts[n] || 0 }));

  const sortSelect = (
    <UnderSelect label={t("ui.sort")} value={sortBy} onChange={setSortBy}
      options={[
        { value: "prospect_grade", label: t("ui.sort.prospect") }, { value: "overall_score", label: t("ui.sort.overall") },
        { value: "PTS", label: t("ui.sort.points") }, { value: "REB", label: t("ui.sort.rebounds") },
        { value: "AST", label: t("ui.sort.assists") }, { value: "GP", label: t("ui.sort.games") },
      ]} />
  );

  const secondary = (
    <>
      <FilterGroup label={t("league.prospect_tier")}>
        <UnderSelect label={t("league.prospect_tier")} value={tier} onChange={setTier}
          options={PROSPECT_TIERS.map(v => ({ value: v, label: t(`tier.${v}`) }))} placeholder={t("ui.any_tier")} />
      </FilterGroup>
      <FilterGroup label={t(`league.${league}.group`)}>
        <UnderSelect label={t(`league.${league}.group`)} value={group} onChange={setGroup} options={meta.groups} placeholder={t(`league.${league}.group_any`)} />
      </FilterGroup>
      <FilterGroup label={t("ui.min_games")}>
        <UnderSelect label={t("ui.min_games")} value={minGp} onChange={setMinGp}
          options={["10", "15", "20", "30"].map(v => ({ value: v, label: t("ui.n_games", { v }) }))} placeholder={t("ui.any")} />
      </FilterGroup>
      <FilterGroup label={t("league.max_age")}>
        <UnderSelect label={t("league.max_age")} value={maxAge} onChange={setMaxAge}
          options={["20", "21", "22", "23", "25"].map(v => ({ value: v, label: t("league.age_or_younger", { v }) }))} placeholder={t("league.any_age")} />
      </FilterGroup>
    </>
  );

  const excludedNote = L.excluded.length > 0 && (
    <p className="pa-list-note">
      {t("league.excluded", { list: L.excluded.join(", "), league: L.name })}
    </p>
  );

  const filters = (
    <>
      <FilterGroup label={t("ui.season")}>
        <UnderSelect big label={t("ui.season")} value={season} onChange={setSeason} options={seasons} />
      </FilterGroup>
      <UnderSearch value={searchInput} onChange={onSearch} />
      <FilterGroup label={t("ui.position")}>
        <PillSet value={pos} onChange={setPos} options={POSITIONS.map(([v, l]) => [v, l || t("ui.all")])} />
      </FilterGroup>
      <FilterGroup label={t("ui.archetype")}>
        <FacetList items={facets} value={arch} onChange={setArch} allCount={meta.arch_total} />
        {excludedNote}
      </FilterGroup>
      {secondary}
    </>
  );
  const sheetFilters = (
    <>
      <FilterGroup label={t("ui.season")}>
        <UnderSelect big label={t("ui.season")} value={season} onChange={setSeason} options={seasons} />
      </FilterGroup>
      <FilterGroup label={t("ui.archetype")}>
        <FacetList chips items={facets} value={arch} onChange={setArch} />
        {excludedNote}
      </FilterGroup>
      <FilterGroup label={t("ui.position")}>
        <PillSet grid value={pos} onChange={setPos} options={POSITIONS.slice(1)} />
      </FilterGroup>
      {secondary}
      <FilterGroup label={t("ui.sort")}>{sortSelect}</FilterGroup>
    </>
  );

  const chips = [
    arch && { key: "arch", label: <En>{arch}</En>, aria: arch, color: ARCHETYPE_COLOR[arch], onClear: () => setArch("") },
    pos && { key: "pos", label: pos, onClear: () => setPos("") },
    tier && { key: "tier", label: t(`tier.${tier}`), color: TIER_COLOR[tier], onClear: () => setTier("") },
    group && { key: "group", label: group, onClear: () => setGroup("") },
    minGp && { key: "gp", label: t("ui.n_games", { v: minGp }), onClear: () => setMinGp("") },
    maxAge && { key: "age", label: t("league.age_chip", { n: maxAge }), onClear: () => setMaxAge("") },
  ].filter(Boolean);

  return (
    <>
      <SEO title={L.name} description={t(`league.${league}.seo`)} path={L.path} />
      <ListingPage
        tint={tint}
        filters={filters}
        sheetFilters={sheetFilters}
        filterCount={filterCount}
        onReset={clearFilters}
        chips={chips}
        summary={loading ? null : t("ui.showing_of", { shown: fmtNumber(players.length), total: fmtNumber(meta.total) })}
        resultLabel={loading ? t("ui.show_players") : t("ui.show_n", { n: fmtNumber(meta.total) })}
        search={<UnderSearch filled value={searchInput} onChange={onSearch}
          placeholder={meta.pool ? t("ui.search_n", { n: fmtNumber(meta.pool) }) : t("ui.search_players")} />}
      >
        <ListingHero
          art={arch ? archetypeArt(arch) : null}
          eyebrow={arch ? t("players.arch_eyebrow", { n: meta.total }) : `${t(`league.${league}.kicker`)} · ${season}`}
          title={arch ? <En>{arch}</En> : t(`league.${league}.title`)}
          blurb={arch ? t(`arch.blurb.${arch}`) : t(`league.${league}.blurb`)}
          aside={<><span className="pa-flabel">{t("ui.sort")}</span>{sortSelect}</>}
        />

        {error ? (
          <ErrorState onRetry={load} />
        ) : loading ? (
          <SkeletonGrid count={6} height={380} label={t("ui.loading_players", { season })} />
        ) : noData ? (
          <EmptyState tint={L.accent} title={t("league.no_data", { league: L.name, season })}
            body={t("league.no_data_body", { cmd: L.fetchCmd, season })} />
        ) : players.length === 0 ? (
          <EmptyState tint={tint} title={t("ui.no_match")}
            body={search ? t("ui.no_match_search", { q: search, season }) : t("ui.no_match_body", { season })}
            actions={[{ label: t("ui.clear_filters"), primary: true, onClick: clearFilters }]} />
        ) : (
          <>
            <CardGrid>
              {players.map((p, i) => (
                <div key={`${p.PLAYER_NAME}-${p.TEAM_ABBREVIATION || ""}-${i}`} className="pa-card-stack">
                  <PlayerCard
                    player={{ ...p, overall_tier: p.overall_tier || "", league: L.cardLeague }}
                    rank={p.overall_score != null && (sortBy === "overall_score" || sortBy === "prospect_grade") ? i + 1 : null}
                    season={season}
                    league={league}
                    expandable
                  />
                  <ProspectStrip p={p} accent={L.accent} />
                </div>
              ))}
            </CardGrid>
            <LoadMore shown={players.length} total={meta.total} onMore={loadMore} loading={more} />
          </>
        )}
      </ListingPage>
    </>
  );
}
