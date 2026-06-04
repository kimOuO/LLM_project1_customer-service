import "./globals.css";

export const metadata = {
  title: "Customer Service Agent",
  description: "ReAct + LangGraph customer service agent UI",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="zh-Hant">
      <body>{children}</body>
    </html>
  );
}
