import { useEffect, useState } from "react";
import { api } from "../../api";
import { history, pickSeasons } from "../../lib/history";

/** fn() bir söz döner; {data, error, loading, noData}. deps değişince yeniden yükler. */
export function useHistory(fn, deps) {
  const [st, setSt] = useState({ data: null, error: null, loading: true });
  useEffect(() => {
    let live = true;
    setSt((s) => ({ ...s, loading: true, error: null }));
    fn().then((data) => live && setSt({ data, error: null, loading: false }))
      .catch((error) => live && setSt({ data: null, error, loading: false }));
    return () => { live = false; };
  }, deps); // eslint-disable-line react-hooks/exhaustive-deps
  return { ...st, noData: !!st.error?.noData };
}

// /api/history/seasons tek kez çekilir (modül önbelleği); hata olursa sonraki çağrıda yeniden denenir.
let seasonsReq = null;
const loadDerivedSeasons = () => (seasonsReq ||= history.seasons().catch(() => { seasonsReq = null; return null; }));

/** Sezon açılır listesi. source verilirse (f1/f2/f3/f3_archetypes/f4/f4_archetypes) yalnız türetilmiş dolu sezonlar;
 *  kaynak boşsa ya da uç yoksa tüm NBA sezonlarına düşer. */
export function useSeasons(source) {
  const [seasons, setSeasons] = useState([]);
  useEffect(() => {
    let live = true;
    const fallback = () => api.seasons().then((d) => (d.seasons || []).map((x) => (typeof x === "string" ? x : x.season || x.id)).filter(Boolean)).catch(() => []);
    (source ? loadDerivedSeasons() : Promise.resolve(null))
      .then((d) => pickSeasons(d, source) || fallback())
      .then((list) => live && setSeasons(list));
    return () => { live = false; };
  }, [source]);
  return seasons;
}

/** Yazı kutusu değerini gecikmeli yayar (min uzunluk altında boş). */
export function useDebounced(value, min = 0, ms = 300) {
  const [v, setV] = useState("");
  useEffect(() => {
    const id = setTimeout(() => setV(value.trim().length >= min ? value.trim() : ""), ms);
    return () => clearTimeout(id);
  }, [value, min, ms]);
  return v;
}
