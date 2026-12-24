import type { Metadata } from "next";
import Link from "next/link";
import WebMark from "@/components/WebMark";
import "../globals.css";

export const metadata: Metadata = { title: "Admin", robots: { index: false, follow: false } };

export default function AdminLayout({ children }: LayoutProps<"/admin">) {
  return (
    <html lang="en">
      <body style={{ fontFamily: "system-ui, sans-serif" }}>
        <header className="top">
          <div className="wrap top-in">
            <Link href="/admin" className="logo">
              <WebMark /> Admin
            </Link>
            <nav className="nav-wide" style={{ display: "flex" }}>
              <Link href="/admin">Requests &amp; visits</Link>
              <Link href="/admin/testimonials">Testimonials</Link>
              <Link href="/admin/posts">Guides</Link>
              <Link href="/">Website</Link>
            </nav>
          </div>
        </header>
        <main className="band">
          <div className="wrap">{children}</div>
        </main>
      </body>
    </html>
  );
}
