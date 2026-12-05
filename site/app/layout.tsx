import type { Metadata, Viewport } from "next";
import "./globals.css";

const title = "CloudLeak: find the money your AWS account is leaking";
const description =
  "A read-only CLI and GitHub Action that prices every AWS leak in USD/month and gives you the exact CLI and Terraform fix. The demo account leaks $398.21/month.";

// Absolute base for the Open Graph image URL (LinkedIn needs one). SITE_URL overrides it at
// build time; Fredrin Hosting doesn't expose variables to the build, so fall back to the live URL.
const siteUrl = process.env.SITE_URL || "https://cloudleak.fredrin.dev";

export const metadata: Metadata = {
  metadataBase: new URL(siteUrl),
  alternates: { canonical: "/" },
  title,
  description,
  openGraph: {
    title,
    description,
    type: "website",
    url: "/",
    images: [{ url: "/og.png", width: 1200, height: 630, alt: "CloudLeak demo report: $398.21/month of AWS waste" }],
  },
  twitter: { card: "summary_large_image", title, description, images: ["/og.png"] },
  icons: { icon: "/favicon.svg" },
};

export const viewport: Viewport = { themeColor: "#e5484d" };

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body className="font-sans antialiased">{children}</body>
    </html>
  );
}
