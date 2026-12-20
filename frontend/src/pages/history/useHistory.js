import { useEffect, useState } from "react";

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
