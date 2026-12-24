import type { Metadata } from "next";
import NotFoundBody from "@/components/NotFoundBody";
import "./globals.css";

export const metadata: Metadata = { title: "404" };

export default function GlobalNotFound() {
  return (
    <html lang="en">
      <body>
        <NotFoundBody />
      </body>
    </html>
  );
}
