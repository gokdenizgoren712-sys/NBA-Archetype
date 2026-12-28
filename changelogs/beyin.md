# CHANGELOG — `beyin` branch (changelogs/beyin.md)

Kapsam: AvenoxBeyin ikinci beyin kurulumu (beyin.py, .claude/scripts/beyin_v3_*, .agents/.kiro/.claude skill'leri,
companion klasörü, knowledge/ notları, hook'lar).

## [Yayınlanmamış]

## v2.6.3 — 2026-12-09 (main'e çıktı)

### Eklendi
- `.agents/skills` ve `.kiro/skills` aynaları (mevcut proje skill'leri dahil).
- `docs/plans/ROADMAP.md`: çalışma modeli, oturum/dal tablosu, sürümler, açık işler, kalıcı kararlar.
- `knowledge/primary-arch-calisma-modeli.md`, `knowledge/primary-arch-yol-haritasi-2026-12-08.md`.

### Değişti
- Oturum günlükleri (`daily/`, `receipts/`, `knowledge/v3/`) `.gitignore`'a alındı (Stop hook'u takipsiz dosya döngüsü).

## v2.6.2 — 2026-12-08 (main'e çıktı)

### Eklendi
- AvenoxBeyin 3.23.0, avenoxai/avenoxbeyin v3.23.0 etiketinden kendi `build_v3_release.py` betiğiyle üretilen paketle
  resmi `install_v3.py` ile kuruldu (resmi release indirmesi bulut ortamında engelli). `beyin.py doctor` temiz.
- Örnek kayıt `knowledge/buyuk-oyunlar-beklemede.md`, `sync` + `context` ile geri okundu.
- `.gitleaks.toml`: `beyin_v3_yakala.py` Windows COM GUID tablosu için yol istisnası (yanlış pozitif).

### Bilinen
- Hook yolları `/home/user/NBA-Archetype`'a bağlı; yerel makinede farklı yolda hook'lar hata verir
  (`docs/v3/MULTI-MACHINE.md`). Durum dizini `/root/.local/state/beyin-v3` oturum başına yeniden oluşur.
- Güncelleme: `python3 beyin.py update` (ağ erişimi gerekir; bulutta release indirmesi engelli olabilir).
