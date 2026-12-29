import { useEffect, useState } from "react";
import App from "./App";
import CountryPage from "./CountryPage";
import ProductPage from "./ProductPage";
import { currentPath, navigate } from "./nav";

function parseRoute(path: string) {
  const country = path.match(/^\/country\/(\d+)$/);
  if (country) return { page: "country" as const, code: Number(country[1]) };
  const product = path.match(/^\/product\/([^/]+)$/);
  if (product) return { page: "product" as const, code: decodeURIComponent(product[1]) };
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
      </nav>
      {route.page === "country" ? <CountryPage key={route.code} code={route.code} /> : null}
      {route.page === "product" ? <ProductPage key={route.code} code={route.code} /> : null}
      {route.page === "map" ? <App /> : null}
    </div>
  );
}
