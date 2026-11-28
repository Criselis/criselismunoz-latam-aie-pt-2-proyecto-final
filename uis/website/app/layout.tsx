import type { Metadata } from "next";
import { Geist } from "next/font/google";
import "./globals.css";

// Only Geist Sans: the public site uses no monospace text, so preloading
// Geist Mono competed with the hero font for bandwidth on first load.
const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "Nexova - Consultora de Recursos Humanos y Talento",
  description: "Consultora de recursos humanos y adquisición de talento con más de 10 años ayudando a empresas de tecnología, retail y servicios financieros a encontrar y desarrollar el mejor talento.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="es"
      className={`${geistSans.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}
