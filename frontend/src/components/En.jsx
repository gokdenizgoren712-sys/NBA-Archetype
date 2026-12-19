// Türkçe sayfada bilerek İngilizce kalan terim (lig adı, arketip adı, marka) — lang="en" tarayıcıya
// doğru büyük/küçük harf kuralını söyler (CSS uppercase'te "Initiator" → "INITIATOR", "İNİTİATOR" değil).
export default function En({ as: Tag = "span", children, ...props }) {
  return <Tag lang="en" {...props}>{children}</Tag>;
}
