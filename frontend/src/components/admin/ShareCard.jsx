// Paylaşım kartı (PNG, Primary Arch markası) için AYRILMIŞ YER — sonraki tur.
//
// Sözleşme (şimdiden sabit, ContentTable her tabloda bunu çağırır):
//   table : {key, title, columns, rows}   — kartın kaynağı olan tablo
//   kind  : "top5" | "player-row" | undefined — kart türü (top-5 listesi / tek oyuncu satırı)
//   onPick: (rowIndex) => void             — (ileride) tek oyuncu kartı için satır seçimi
// Şimdilik görünmez bir yer tutucu çizer: düğme yok, hiçbir şey indirmez. Uygulandığında yalnız bu dosya değişir.
export default function ShareCardSlot() {
  return null;
}
