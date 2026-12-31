import type { ReactNode } from "react";

export default function PageFrame({
  title,
  controls,
  children,
}: {
  title: string;
  controls: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="page">
      <header className="topbar">
        <div>
          <h1>{title}</h1>
          <p className="source">Source: UN Comtrade</p>
        </div>
        <div className="controls">{controls}</div>
      </header>
      <div className="detail-page">{children}</div>
    </div>
  );
}
