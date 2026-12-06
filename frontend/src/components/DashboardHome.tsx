import { useEffect, useState } from "react";
import { useApi } from "../hooks/useApi";

type DashboardData = Record<string, unknown>;

type Metric = {
  label: string;
  value: string | number | boolean;
};

const endpointMap: Record<string, string> = {
  super_admin: "/dashboard/global",
  hospital_admin: "/dashboard/hospital",
  doctor: "/dashboard/doctor",
  nurse: "/dashboard/nurse",
  receptionist: "/dashboard/receptionist",
  lab_technician: "/dashboard/laboratory",
  pharmacist: "/dashboard/pharmacy",
  accountant: "/dashboard/accounting",
  patient: "/dashboard/patient",
  radiology_technician: "/dashboard/radiology",
  radiologist: "/dashboard/radiology",
};

function formatLabel(value: string) {
  return value
    .replaceAll("_", " ")
    .replace(/\b\w/g, (character) => character.toUpperCase());
}

function extractMetrics(data: Record<string, unknown>, parent = ""): Metric[] {
  const metrics: Metric[] = [];

  for (const [key, value] of Object.entries(data)) {
    if (
      ["period", "generated_at", "id", "medicine_id"].includes(key) ||
      key.endsWith("_date") ||
      key.endsWith("_at") ||
      Array.isArray(value) ||
      value === null ||
      value === undefined
    ) {
      continue;
    }

    const label = parent ? `${parent} - ${formatLabel(key)}` : formatLabel(key);

    if (typeof value === "object") {
      metrics.push(...extractMetrics(value as Record<string, unknown>, label));
    } else if (
      typeof value === "string" ||
      typeof value === "number" ||
      typeof value === "boolean"
    ) {
      metrics.push({ label, value });
    }
  }

  return metrics;
}

export default function DashboardHome({ role }: { role: string }) {
  const { request } = useApi();
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;

    async function loadDashboard() {
      setLoading(true);
      setError("");

      try {
        const endpoint = endpointMap[role];

        if (!endpoint) {
          throw new Error("Dashboard not available for this role.");
        }

        const response = await request(endpoint);
        const result = await response.json();

        if (!response.ok) {
          throw new Error(
            typeof result.detail === "string"
              ? result.detail
              : "Unable to load dashboard.",
          );
        }

        if (active) {
          setData(result);
        }
      } catch (err) {
        if (active) {
          setError(
            err instanceof Error ? err.message : "Something went wrong.",
          );
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    }

    loadDashboard();

    return () => {
      active = false;
    };
  }, [role, request]);

  if (loading) {
    return (
      <div className="rounded-xl bg-white p-8 text-center text-gray-500 shadow">
        Loading dashboard...
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-red-700">
        <p className="font-semibold">Dashboard could not be loaded</p>
        <p className="mt-2 text-sm">{error}</p>
      </div>
    );
  }

  if (!data) {
    return null;
  }

  const metrics = extractMetrics(data);

  return (
    <section className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-gray-900">
          {formatLabel(role)} Dashboard
        </h2>
        <p className="mt-1 text-sm text-gray-500">
          Overview of your hospital activities and records.
        </p>
      </div>

      {metrics.length === 0 ? (
        <div className="rounded-xl bg-white p-6 text-gray-500 shadow">
          No dashboard metrics available.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {metrics.map((metric, index) => (
            <div
              key={`${metric.label}-${index}`}
              className="rounded-xl border border-gray-200 bg-white p-5 shadow-sm"
            >
              <p className="text-sm font-medium text-gray-500">
                {metric.label}
              </p>
              <p className="mt-3 break-words text-2xl font-bold text-gray-900">
                {typeof metric.value === "number"
                  ? metric.value.toLocaleString()
                  : String(metric.value)}
              </p>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
