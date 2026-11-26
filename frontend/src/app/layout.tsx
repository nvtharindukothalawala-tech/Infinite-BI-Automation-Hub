import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Infinite BI | Management Dashboard",
  description:
    "Infinite Business Ventures - Sales Analytics and Reporting Automation",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body
        className="antialiased"
        style={{
          fontFamily:
            'Arial, Helvetica, system-ui, sans-serif',
        }}
      >
        {children}
      </body>
    </html>
  );
}
