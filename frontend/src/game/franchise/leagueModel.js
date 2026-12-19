// Franchise ligi — görünüm modeli (saf; node testli). Sunucu otoritedir; burada yalnız sayaç/durum etiketleri türetilir.

/** Sayaç: sunucunun görünüm anında verdiği ms'den, görünüm alındığından beri geçen ms düşülür (her sayaç kendi ms değeriyle gelir). */
export function secsLeft(ms, elapsedMs = 0) {
  return ms == null ? null : Math.max(0, Math.ceil((ms - elapsedMs) / 1000));
}

/** Lig durumundan ekran bayrakları. */
export function leagueStatus(view) {
  const lg = view?.league;
  const you = view?.room?.you;
  const phase = view?.phase;
  const clock = view?.room?.on_clock ?? null;
  const me = lg?.humans?.find((h) => h.team === you);
  const po = view?.playoffs;
  return {
    phase,
    draftClock: phase === "draft" ? clock : null,
    yourTurn: phase === "draft" && clock === you,
    iAmReady: !!me?.ready && phase === "roster",
    pendingDecision: !!view?.pending_decision,
    inSeries: !!(po && po.user_in && !po.out),
  };
}

/** Yılan sıra etiketi: seq = [takım indeksleri]; her takım kaç kez seçti → "1·2·3·3·2·1" biçiminde. */
export function snakeLabel(seq) {
  return (seq || []).map((i) => i + 1).join("·");
}
