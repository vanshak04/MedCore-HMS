import { useState, type SubmitEvent } from "react";
import { useNavigate } from "react-router";
import { useApi } from "../hooks/useApi";

type SearchResult = {
  id: string;
  type?: string;
  title?: string;
  subtitle?: string;
};

type SearchResponse = {
  query: string;
  results: Record<string, SearchResult[]>;
  generated_at: string;
};

function getResultRoute(category: string, item: SearchResult, role?: string) {
  const normalized = category.toLowerCase().replaceAll("-", "_");

  const routes: Record<string, string> = {
    encounters: `/encounters?encounterId=${encodeURIComponent(item.id)}`,
    prescriptions: "/prescriptions",
    lab_orders: "/lab-orders",
    lab_reports: "/lab-orders",
    radiology_orders: "/radiology-orders",
    radiology_reports: "/radiology-orders",
    invoices: "/billing",
    payments: "/billing",
    appointments: "/appointments",
    vitals: "/vitals",
    medicines: "/billing",
    pharmacy: "/billing",
    notifications: "/notifications",
  };

  if (normalized === "patients") {
    return role === "patient" ? "/patient-portal" : null;
  }

  if (
    normalized === "staff" ||
    normalized === "users" ||
    normalized === "hospitals"
  ) {
    return null;
  }

  return routes[normalized] || null;
}

export default function GlobalSearch() {
  const { request } = useApi();
  const navigate = useNavigate();

  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResponse["results"]>({});
  const [hasSearched, setHasSearched] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleSearch = async (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();

    const searchTerm = query.trim();

    if (searchTerm.length < 2) {
      setError("Enter at least 2 characters.");
      setResults({});
      setHasSearched(false);
      return;
    }

    setLoading(true);
    setError("");
    setResults({});
    setHasSearched(false);

    try {
      const response = await request(
        `/search/?q=${encodeURIComponent(searchTerm)}&limit=10`,
      );

      const data: SearchResponse & { detail?: string } = await response.json();

      if (!response.ok) {
        throw new Error(
          typeof data.detail === "string" ? data.detail : "Search failed.",
        );
      }

      setResults(data.results || {});
      setHasSearched(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      setLoading(false);
    }
  };

  const clearSearch = () => {
    setQuery("");
    setResults({});
    setError("");
    setHasSearched(false);
  };

  const resultCount = Object.values(results).reduce(
    (total, items) => total + items.length,
    0,
  );

  return (
    <section className="relative w-full">
      <form onSubmit={handleSearch} className="flex gap-2">
        <div className="relative min-w-0 flex-1">
          <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-gray-400">
            <svg
              xmlns="http://www.w3.org/2000/svg"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              className="h-5 w-5"
            >
              <circle cx="11" cy="11" r="7" />
              <path d="m20 20-4-4" />
            </svg>
          </span>

          <input
            type="search"
            value={query}
            onChange={(event) => {
              setQuery(event.target.value);
              setError("");
            }}
            placeholder="Search patients, appointments, records..."
            aria-label="Global search"
            className="w-full rounded-lg border border-gray-300 py-3 pl-10 pr-4 outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
          />
        </div>

        {query && (
          <button
            type="button"
            onClick={clearSearch}
            className="rounded-lg border border-gray-300 px-3 py-2 text-gray-600 hover:bg-gray-100"
          >
            Clear
          </button>
        )}

        <button
          type="submit"
          disabled={loading}
          className="rounded-lg bg-blue-600 px-5 py-3 text-white hover:bg-blue-700 disabled:opacity-50"
        >
          {loading ? "..." : "Search"}
        </button>
      </form>

      {error && <p className="mt-2 text-sm text-red-600">{error}</p>}

      {(hasSearched || loading) && (
        <div className="absolute left-0 right-0 top-full z-50 mt-2 max-h-[70vh] overflow-y-auto rounded-xl border border-gray-200 bg-white shadow-xl">
          {loading && (
            <p className="p-4 text-center text-sm text-gray-500">
              Searching records...
            </p>
          )}

          {!loading && hasSearched && resultCount === 0 && (
            <p className="p-5 text-center text-sm text-gray-500">
              No results found for "{query.trim()}".
            </p>
          )}

          {!loading &&
            Object.entries(results).map(([category, items]) => (
              <div key={category}>
                {items.length > 0 && (
                  <div>
                    <h3 className="bg-gray-50 px-4 py-2 text-xs font-semibold uppercase tracking-wide text-gray-500">
                      {category.replaceAll("_", " ")}
                    </h3>

                    <div className="divide-y divide-gray-100">
                      {items.map((item) => {
                        const destination = getResultRoute(category, item);

                        return (
                          <button
                            key={`${category}-${item.id}`}
                            type="button"
                            disabled={!destination}
                            onClick={() => {
                              if (!destination) return;
                              navigate(destination);
                              clearSearch();
                            }}
                            className="block w-full px-4 py-3 text-left transition hover:bg-blue-50 disabled:cursor-default disabled:hover:bg-white"
                          >
                            <span className="block font-medium text-gray-900">
                              {item.title || "Untitled result"}
                            </span>

                            {item.subtitle && (
                              <span className="mt-1 block text-sm text-gray-500">
                                {item.subtitle}
                              </span>
                            )}

                            {item.type && (
                              <span className="mt-2 inline-block rounded-full bg-blue-50 px-2 py-1 text-xs capitalize text-blue-700">
                                {item.type.replaceAll("_", " ")}
                              </span>
                            )}

                            {!destination && (
                              <span className="mt-1 block text-xs text-gray-400">
                                Direct record navigation is not available yet
                              </span>
                            )}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>
            ))}
        </div>
      )}
    </section>
  );
}
