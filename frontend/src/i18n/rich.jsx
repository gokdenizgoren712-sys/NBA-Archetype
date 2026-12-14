import { Fragment } from "react";
import { splitTemplate } from "./core.js";

/** Çevrilmiş şablona düğüm gömer: rich(t("auth.login.foot"), { link: <Link …/> }).
    Sözcük sırası dile göre değişebilir; eksik değişken boş kalır. */
export function rich(template, nodes) {
  return splitTemplate(template).map((part, i) => (i % 2 === 0
    ? (part ? <Fragment key={i}>{part}</Fragment> : null)
    : <Fragment key={i}>{nodes[part] ?? null}</Fragment>));
}
