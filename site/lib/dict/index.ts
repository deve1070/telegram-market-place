import "server-only";
import type { Locale } from "../i18n";
import am from "./am";
import en, { type Dict } from "./en";

const DICTS: Record<Locale, Dict> = { en, am };

export const getDict = (lang: Locale): Dict => DICTS[lang];
export type { Dict };
