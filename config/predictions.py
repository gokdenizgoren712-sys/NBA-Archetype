# -*- coding: utf-8 -*-
"""Predictions (MVP Ladder / All-Star / All-NBA / ödül mini-merdivenleri) — TEK yerde ağırlıklar ve kurallar.

Bileşenlerin hepsi 0-1 PERSANTİL (havuz içi sıralama) — dönemden bağımsız, sabit ham eşik yok.
Hiçbir sabit maç sayısı eşiği yoktur: havuz ve 65 maç kuralı TAKIMIN o ana kadar oynadığı maça göre hesaplanır
(Aralık'ta ~21 maç, sezon sonunda 82).
"""

SEASON_GAMES = 82
AWARD_MIN_GAMES = 65            # All-NBA / ödül uygunluğu: sezon sonunda ulaşılabilir olmalı
POOL_GP_SHARE = 0.5             # havuz: takımın oynadığı maçların en az bu kadarına çıkmış
POOL_MIN_MPG = 20.0             # maç başı dakika tabanı (maç sayısından bağımsız)
STARTER_GUARDS, STARTER_FRONT, RESERVES = 2, 3, 7

# (overall, BPM, takım galibiyet %, uygunluk) — her satır toplamı 1
WEIGHTS = {
    "mvp":      {"overall": 0.45, "bpm": 0.25, "team": 0.20, "avail": 0.10},
    "all_star": {"overall": 0.55, "bpm": 0.25, "team": 0.10, "avail": 0.10},
    "all_nba":  {"overall": 0.50, "bpm": 0.25, "team": 0.10, "avail": 0.15},
}
# DPOY: savunma arketipi (Anchor/Stopper) + DBPM + stok/blok + uygunluk
DPOY_WEIGHTS = {"arch": 0.35, "dbpm": 0.35, "stocks": 0.20, "avail": 0.10}
SIXTH_WEIGHTS = {"overall": 0.6, "bpm": 0.3, "avail": 0.1}
MIP_WEIGHTS = {"delta": 0.7, "overall": 0.2, "avail": 0.1}
ROY_WEIGHTS = {"overall": 0.6, "bpm": 0.3, "avail": 0.1}
LADDER_SIZE = 10
AWARD_LADDER_SIZE = 5

GUARD_POS, FRONT_POS = ("PG", "SG"), ("SF", "PF", "C")

# Takım -> (konferans, standings TeamSlug). Konferans yapısı sabit; standings dosyasında kısaltma yok.
TEAMS = {
    "ATL": ("East", "hawks"), "BOS": ("East", "celtics"), "BKN": ("East", "nets"), "CHA": ("East", "hornets"),
    "CHI": ("East", "bulls"), "CLE": ("East", "cavaliers"), "DET": ("East", "pistons"), "IND": ("East", "pacers"),
    "MIA": ("East", "heat"), "MIL": ("East", "bucks"), "NYK": ("East", "knicks"), "ORL": ("East", "magic"),
    "PHI": ("East", "sixers"), "TOR": ("East", "raptors"), "WAS": ("East", "wizards"),
    "DAL": ("West", "mavericks"), "DEN": ("West", "nuggets"), "GSW": ("West", "warriors"), "HOU": ("West", "rockets"),
    "LAC": ("West", "clippers"), "LAL": ("West", "lakers"), "MEM": ("West", "grizzlies"), "MIN": ("West", "timberwolves"),
    "NOP": ("West", "pelicans"), "OKC": ("West", "thunder"), "PHX": ("West", "suns"), "POR": ("West", "blazers"),
    "SAC": ("West", "kings"), "SAS": ("West", "spurs"), "UTA": ("West", "jazz"),
}
