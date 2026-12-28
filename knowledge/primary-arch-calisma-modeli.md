---
{
  "kind": "decision",
  "project": "primary-arch",
  "visibility": "internal"
}
---
Primary Arch çalışma modeli (Gökdeniz, 2026-12-07/08): Dispatcher oturumu plan yapar ve işi alan oturumlarına (Games/games, Fantasy/fantasy, Basketball/basketball, Rankit/rankit, Frontend/frontend) dağıtır; alan oturumları onay beklemeden çalışır, yalnız kendi dalına push eder, PR açmaz, main'e merge etmez ve dispatcher'a rapor verir. Dispatcher tüm dalları birleştirip main'e sürümü kendisi çıkarır. Railway main'i otomatik deploy eder. Her commit Güncelleme notları taşır; dal notları changelogs/<dal>.md [Yayınlanmamış] altında. Tam durum ve açık işler: docs/plans/ROADMAP.md
