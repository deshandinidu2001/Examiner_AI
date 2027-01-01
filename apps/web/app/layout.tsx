import type { Metadata } from "next";
import type { ReactNode } from "react";

import "./globals.css";
import "./studio.css";
import "./study-dashboard.css";
import "./lesson-reader.css";
import "./learning-tools.css";
import "./staff.css";

export const metadata: Metadata = {
  description: "Exam practice in Sinhala and English.",
};

export default function RootLayout({ children }: Readonly<{ children: ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
