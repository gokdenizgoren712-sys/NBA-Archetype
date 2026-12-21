import { useEffect, useState } from "react";
import { api } from "../../api";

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

/** NBA sezon listesi (açılır liste için). Hata sessizce boş liste. */
export function useSeasons() {
  const [seasons, setSeasons] = useState([]);
  useEffect(() => {
    api.seasons().then((d) => setSeasons((d.seasons || []).map((x) => (typeof x === "string" ? x : x.season || x.id)).filter(Boolean))).catch(() => {});
  }, []);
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
