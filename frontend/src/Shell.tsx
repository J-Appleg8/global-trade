import { useEffect, useState } from "react";
import App from "./App";
import BalancePage from "./BalancePage";
import CountryPage from "./CountryPage";
import ProductPage from "./ProductPage";
import TopPartnersPage from "./TopPartnersPage";
import { currentPath, navigate } from "./nav";

function parseRoute(path: string) {
  const country = path.match(/^\/country\/(\d+)$/);
  if (country) return { page: "country" as const, code: Number(country[1]) };
  const product = path.match(/^\/product\/([^/]+)$/);
  if (product) return { page: "product" as const, code: decodeURIComponent(product[1]) };
  if (path === "/balance") return { page: "balance" as const };
  if (path === "/top-partners") return { page: "top-partners" as const };
  return { page: "map" as const };
}

export default function Shell() {
  const [path, setPath] = useState(currentPath);

  useEffect(() => {
    const onPop = () => setPath(currentPath());
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const route = parseRoute(path);

  return (
    <div className="shell">
      <nav className="site-nav">
        <button className={route.page === "map" ? "active" : ""} onClick={() => navigate("/")}>
          Map
        </button>
        <button
          className={route.page === "country" ? "active" : ""}
          onClick={() => navigate("/country/842?period=prior_year")}
        >
          Country
        </button>
        <button
          className={route.page === "product" ? "active" : ""}
          onClick={() => navigate("/product/27?period=prior_year&flow=X")}
        >
          Product
        </button>
        <button
          className={route.page === "balance" ? "active" : ""}
          onClick={() => navigate("/balance?reporter=842&period=prior_year")}
        >
          Balance
        </button>
        <button
          className={route.page === "top-partners" ? "active" : ""}
          onClick={() => navigate("/top-partners?period=prior_year")}
        >
          Top partners
        </button>
      </nav>
      {route.page === "country" ? <CountryPage key={route.code} code={route.code} /> : null}
      {route.page === "product" ? <ProductPage key={route.code} code={route.code} /> : null}
      {route.page === "balance" ? <BalancePage /> : null}
      {route.page === "top-partners" ? <TopPartnersPage /> : null}
      {route.page === "map" ? <App /> : null}
    </div>
  );
}
