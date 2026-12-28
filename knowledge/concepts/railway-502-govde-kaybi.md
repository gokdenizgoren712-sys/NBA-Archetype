---
{
  "kind": "concept",
  "project": "primary-arch",
  "visibility": "internal",
  "evidence_refs": [
    "changelogs/fantasy.md"
  ]
}
---
Railway ağ geçidi uygulamanın 502 (muhtemelen 503/504) yanıtlarını kendi sayfasıyla değiştirir: JSON detail kaybolur, istemci 'Request failed (502)' görür. Yukarı akış (Yahoo, LLM) hatalarını 502 yerine 424 ile döndür; 401 istemcide oturum kapatır → 409 kullan. Canlı kanıt: 2026-12-13 Yahoo lig listesi — uygulama logunda 502 + Yahoo 403 vardı, ekranda mesaj yoktu. Çözüm commit: Fantasy/Yahoo 424 (changelogs/fantasy.md). Kaynak: changelogs/fantasy.md
