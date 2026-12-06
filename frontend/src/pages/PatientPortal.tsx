import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router";
import { apiRequest } from "../services/api";
import { useAuth } from "../context/AuthContext";

declare global {
  interface Window {
    Razorpay?: new (options: {
      key: string;
      amount: number;
      currency: string;
      name: string;
      description: string;
      order_id: string;
      handler: (response: {
        razorpay_order_id: string;
        razorpay_payment_id: string;
        razorpay_signature: string;
      }) => void;
      modal?: {
        ondismiss?: () => void;
      };
    }) => {
      open: () => void;
    };
  }
}

type PortalTab =
  | "profile"
  | "records"
  | "labs"
  | "prescriptions"
  | "invoices"
  | "payments";

type PortalData = {
  [key: string]: unknown;
};

type Pagination = {
  page: number;
  limit: number;
  total: number;
  total_pages: number;
};

type Invoice = PortalData & {
  id: string;
  invoice_number: string;
  total?: number;
  total_amount?: number;
  amount_paid: number;
  balance_due: number;
  currency: string;
  status: string;
};

const tabs: { id: PortalTab; label: string }[] = [
  { id: "profile", label: "My Profile" },
  { id: "records", label: "Medical Records" },
  { id: "labs", label: "Lab Reports" },
  { id: "prescriptions", label: "Prescriptions" },
  { id: "invoices", label: "Invoices" },
  { id: "payments", label: "Payments" },
];

function formatLabel(value: string) {
  return value
    .replaceAll("_", " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function formatValue(value: unknown): string {
  if (value === null || value === undefined || value === "") {
    return "—";
  }

  if (typeof value === "boolean") {
    return value ? "Yes" : "No";
  }

  if (Array.isArray(value)) {
    return value.length ? `${value.length} items` : "None";
  }

  if (typeof value === "object") {
    return "Details";
  }

  return String(value);
}

function ValueDisplay({ value }: { value: unknown }) {
  if (value === null || value === undefined || value === "") {
    return <span>—</span>;
  }

  if (typeof value === "boolean") {
    return <span>{value ? "Yes" : "No"}</span>;
  }

  if (Array.isArray(value)) {
    if (value.length === 0) return <span>None</span>;

    return (
      <ul className="list-inside list-disc space-y-1">
        {value.map((item, index) => (
          <li key={index}>
            {typeof item === "object" && item !== null ? (
              <ValueDisplay value={item} />
            ) : (
              String(item)
            )}
          </li>
        ))}
      </ul>
    );
  }

  if (typeof value === "object") {
    const entries = Object.entries(value as Record<string, unknown>).filter(
      ([, nestedValue]) => nestedValue !== undefined && nestedValue !== null,
    );

    if (entries.length === 0) return <span>—</span>;

    return (
      <dl className="mt-2 grid gap-2 rounded-lg bg-gray-50 p-3 sm:grid-cols-2">
        {entries.map(([key, nestedValue]) => (
          <div key={key} className="min-w-0">
            <dt className="text-xs font-medium text-gray-500">
              {formatLabel(key)}
            </dt>
            <dd className="mt-1 break-words text-sm text-gray-800">
              <ValueDisplay value={nestedValue} />
            </dd>
          </div>
        ))}
      </dl>
    );
  }

  return <span>{String(value)}</span>;
}

function formatDate(value: unknown) {
  if (typeof value !== "string") return "—";

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) return value;

  return date.toLocaleString();
}

function formatMoney(value: unknown, currency = "INR") {
  const amount = Number(value);

  if (!Number.isFinite(amount)) return "—";

  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency,
  }).format(amount);
}

function Status({ value }: { value: unknown }) {
  const status = String(value || "unknown");
  const normalized = status.toLowerCase();

  const color =
    normalized === "paid" ||
    normalized === "completed" ||
    normalized === "dispensed" ||
    normalized === "verified" ||
    normalized === "captured" ||
    normalized === "approved"
      ? "bg-green-100 text-green-700"
      : normalized === "pending" ||
          normalized === "partially_paid" ||
          normalized === "in_progress" ||
          normalized === "partially_dispensed"
        ? "bg-yellow-100 text-yellow-700"
        : normalized === "cancelled" || normalized === "failed"
          ? "bg-red-100 text-red-700"
          : "bg-gray-100 text-gray-700";

  return (
    <span className={`rounded-full px-3 py-1 text-xs font-medium ${color}`}>
      {formatLabel(status)}
    </span>
  );
}

function DataCard({
  title,
  data,
  excluded = [],
}: {
  title: string;
  data: PortalData;
  excluded?: string[];
}) {
  const entries = Object.entries(data).filter(
    ([key, value]) =>
      !excluded.includes(key) && value !== undefined && value !== null,
  );

  return (
    <article className="rounded-xl border bg-white p-5 shadow-sm">
      <h3 className="mb-4 font-semibold text-gray-900">{title}</h3>

      {entries.length === 0 ? (
        <p className="text-sm text-gray-500">No details available.</p>
      ) : (
        <dl className="grid gap-4 sm:grid-cols-2">
          {entries.map(([key, value]) => (
            <div key={key} className="min-w-0">
              <dt className="text-xs font-medium uppercase text-gray-500">
                {formatLabel(key)}
              </dt>
              <dd className="mt-1 break-words text-sm text-gray-900">
                {key.includes("_at") || key.endsWith("_date") ? (
                  formatDate(value)
                ) : (
                  <ValueDisplay value={value} />
                )}
              </dd>
            </div>
          ))}
        </dl>
      )}
    </article>
  );
}

export default function PatientPortal() {
  const { accessToken, refreshAccessToken, user } = useAuth();
  const navigate = useNavigate();

  const [activeTab, setActiveTab] = useState<PortalTab>("profile");
  const [profile, setProfile] = useState<PortalData | null>(null);
  const [records, setRecords] = useState<PortalData[]>([]);
  const [vitals, setVitals] = useState<PortalData[]>([]);
  const [items, setItems] = useState<PortalData[]>([]);
  const [pagination, setPagination] = useState<Pagination | null>(null);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const [paymentLoading, setPaymentLoading] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [razorpayReady, setRazorpayReady] = useState(
    typeof window !== "undefined" && Boolean(window.Razorpay),
  );

  const request = useCallback(
    async (endpoint: string, options: RequestInit = {}) => {
      return apiRequest(endpoint, {
        ...options,
        accessToken,
        refreshAccessToken,
      });
    },
    [accessToken, refreshAccessToken],
  );

  useEffect(() => {
    if (window.Razorpay) {
      return;
    }

    const existingScript =
      document.querySelector<HTMLScriptElement>("#razorpay-checkout");

    if (existingScript) {
      const handleLoad = () => setRazorpayReady(Boolean(window.Razorpay));
      existingScript.addEventListener("load", handleLoad);
      return () => existingScript.removeEventListener("load", handleLoad);
    }

    const script = document.createElement("script");
    script.id = "razorpay-checkout";
    script.src = "https://checkout.razorpay.com/v1/checkout.js";
    script.async = true;

    script.onload = () => setRazorpayReady(Boolean(window.Razorpay));
    script.onerror = () => setError("Unable to load Razorpay checkout.");

    document.body.appendChild(script);
  }, []);

  const loadProfile = useCallback(async () => {
    const response = await request("/patient-portal/me");
    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.detail || "Unable to load your profile");
    }

    setProfile(data);
  }, [request]);

  const loadRecords = useCallback(async () => {
    const response = await request(
      `/patient-portal/records?page=${page}&limit=20`,
    );
    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.detail || "Unable to load medical records");
    }

    setRecords(data.encounters || []);
    setVitals(data.vitals || []);
    setPagination(data.pagination || null);
  }, [page, request]);

  const loadList = useCallback(
    async (endpoint: string) => {
      const response = await request(`${endpoint}?page=${page}&limit=20`);
      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Unable to load information");
      }

      setItems(data.items || []);
      setPagination(data.pagination || null);
    },
    [page, request],
  );

  const loadCurrentTab = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      if (activeTab === "profile") {
        await loadProfile();
      } else if (activeTab === "records") {
        await loadRecords();
      } else if (activeTab === "labs") {
        await loadList("/patient-portal/lab-reports");
      } else if (activeTab === "prescriptions") {
        await loadList("/patient-portal/prescriptions");
      } else if (activeTab === "invoices") {
        await loadList("/patient-portal/invoices");
      } else if (activeTab === "payments") {
        await loadList("/patient-portal/payments");
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load portal data",
      );
    } finally {
      setLoading(false);
    }
  }, [activeTab, loadList, loadProfile, loadRecords]);

  useEffect(() => {
    let active = true;
    queueMicrotask(() => {
      if (active) void loadCurrentTab();
    });
    return () => {
      active = false;
    };
  }, [loadCurrentTab]);

  const changeTab = (tab: PortalTab) => {
    setActiveTab(tab);
    setPage(1);
    setItems([]);
    setRecords([]);
    setVitals([]);
    setPagination(null);
    setError("");
    setMessage("");
  };

  const payInvoice = async (invoice: Invoice) => {
    const invoiceId = String(invoice.id || "");
    const balance = Number(invoice.balance_due);
    const key = import.meta.env.VITE_RAZORPAY_KEY_ID;

    if (!invoiceId || !Number.isFinite(balance) || balance <= 0) {
      setError("This invoice does not have a payable balance.");
      return;
    }

    if (!key) {
      setError("Razorpay Key ID is not configured.");
      return;
    }

    if (!window.Razorpay || !razorpayReady) {
      setError("Razorpay checkout is not ready. Please try again.");
      return;
    }

    setPaymentLoading(invoiceId);
    setError("");
    setMessage("");

    try {
      const orderResponse = await request(
        `/billing/invoices/${invoiceId}/razorpay-order`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            amount: balance,
            payment_method: "razorpay",
          }),
        },
      );

      const orderData = await orderResponse.json();

      if (!orderResponse.ok) {
        throw new Error(orderData.detail || "Unable to create payment order");
      }

      const order = orderData.razorpay_order;

      if (!order?.id || !order?.amount || !order?.currency) {
        throw new Error("Invalid payment order response");
      }

      const checkout = new window.Razorpay({
        key,
        amount: order.amount,
        currency: order.currency,
        name: "MedCore HMS",
        description: `Invoice ${invoice.invoice_number}`,
        order_id: order.id,
        handler: async (paymentResponse) => {
          try {
            const verifyResponse = await request("/billing/razorpay/verify", {
              method: "POST",
              headers: {
                "Content-Type": "application/json",
              },
              body: JSON.stringify(paymentResponse),
            });

            const verifyData = await verifyResponse.json();

            if (!verifyResponse.ok) {
              throw new Error(
                verifyData.detail || "Payment verification failed",
              );
            }

            setMessage(
              verifyData.message ||
                "Payment signature verified. Awaiting gateway capture confirmation.",
            );

            window.dispatchEvent(new Event("notifications-updated"));

            setActiveTab("payments");
            setPage(1);
          } catch (err) {
            setError(
              err instanceof Error ? err.message : "Unable to verify payment",
            );
          } finally {
            setPaymentLoading("");
          }
        },
        modal: {
          ondismiss: () => {
            setPaymentLoading("");
          },
        },
      });

      checkout.open();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to start payment");
      setPaymentLoading("");
    }
  };

  const renderList = (
    data: PortalData[],
    emptyMessage: string,
    titleField: string,
  ) => {
    if (data.length === 0) {
      return (
        <div className="rounded-xl border bg-white p-8 text-center text-gray-500">
          {emptyMessage}
        </div>
      );
    }

    return (
      <div className="space-y-4">
        {data.map((item, index) => {
          const title = formatValue(
            item[titleField] ??
              item.invoice_number ??
              item.medicine_name ??
              item.id ??
              `Record ${index + 1}`,
          );

          return (
            <DataCard
              key={String(item.id ?? index)}
              title={title}
              data={item}
              excluded={["id", "hospital_id", "patient_id", "user_id"]}
            />
          );
        })}
      </div>
    );
  };

  const renderPagination = () => {
    if (!pagination || pagination.total_pages <= 1) return null;

    return (
      <div className="mt-6 flex items-center justify-between">
        <button
          disabled={page <= 1 || loading}
          onClick={() => setPage((current) => current - 1)}
          className="rounded-lg border px-4 py-2 disabled:opacity-40"
        >
          Previous
        </button>

        <span className="text-sm text-gray-500">
          Page {pagination.page} of {pagination.total_pages}
        </span>

        <button
          disabled={page >= pagination.total_pages || loading}
          onClick={() => setPage((current) => current + 1)}
          className="rounded-lg border px-4 py-2 disabled:opacity-40"
        >
          Next
        </button>
      </div>
    );
  };

  if (user?.role !== "patient") {
    return (
      <div className="p-8 text-red-600">
        This portal is only available to patients.
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-6">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="text-sm font-medium text-blue-600">MedCore HMS</p>
          <h1 className="mt-1 text-3xl font-bold text-gray-900">
            Patient Portal
          </h1>
          <p className="mt-2 text-gray-500">
            Access your medical information and billing records.
          </p>
        </div>

        <button
          onClick={() => navigate("/appointments")}
          className="rounded-lg bg-blue-600 px-5 py-3 font-medium text-white hover:bg-blue-700"
        >
          Manage Appointments
        </button>
      </header>

      <nav className="flex gap-2 overflow-x-auto border-b pb-3">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            onClick={() => changeTab(tab.id)}
            className={`whitespace-nowrap rounded-lg px-4 py-2 text-sm font-medium ${
              activeTab === tab.id
                ? "bg-blue-600 text-white"
                : "bg-gray-100 text-gray-700 hover:bg-gray-200"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </nav>

      {error && (
        <div className="rounded-lg bg-red-50 p-4 text-sm text-red-700">
          {error}
        </div>
      )}

      {message && (
        <div className="rounded-lg bg-blue-50 p-4 text-sm text-blue-700">
          {message}
        </div>
      )}

      {loading ? (
        <div className="rounded-xl border bg-white p-10 text-center text-gray-500">
          Loading your information...
        </div>
      ) : (
        <>
          {activeTab === "profile" && profile && (
            <DataCard title="Patient Profile" data={profile} />
          )}

          {activeTab === "records" && (
            <div className="space-y-8">
              <section>
                <h2 className="mb-4 text-xl font-semibold">Encounters</h2>
                {renderList(
                  records,
                  "No medical encounters found.",
                  "chief_complaint",
                )}
              </section>

              <section>
                <h2 className="mb-4 text-xl font-semibold">Vitals</h2>
                {renderList(vitals, "No vitals recorded.", "created_at")}
              </section>
            </div>
          )}

          {activeTab === "labs" &&
            renderList(items, "No approved lab reports found.", "test_name")}

          {activeTab === "prescriptions" &&
            renderList(items, "No prescriptions found.", "created_at")}

          {activeTab === "invoices" && (
            <div className="space-y-4">
              {items.length === 0 ? (
                <div className="rounded-xl border bg-white p-8 text-center text-gray-500">
                  No invoices found.
                </div>
              ) : (
                items.map((rawInvoice, index) => {
                  const invoice = rawInvoice as Invoice;
                  const total = invoice.total_amount ?? invoice.total;

                  return (
                    <article
                      key={String(invoice.id ?? index)}
                      className="rounded-xl border bg-white p-5 shadow-sm"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <div>
                          <h3 className="font-semibold">
                            {formatValue(invoice.invoice_number)}
                          </h3>
                          <p className="mt-1 text-sm text-gray-500">
                            {formatDate(invoice.created_at)}
                          </p>
                        </div>
                        <Status value={invoice.status} />
                      </div>

                      <div className="mt-5 grid gap-4 sm:grid-cols-3">
                        <div>
                          <p className="text-xs text-gray-500">Total</p>
                          <p className="mt-1 font-semibold">
                            {formatMoney(total, invoice.currency || "INR")}
                          </p>
                        </div>

                        <div>
                          <p className="text-xs text-gray-500">Paid</p>
                          <p className="mt-1 font-semibold">
                            {formatMoney(
                              invoice.amount_paid,
                              invoice.currency || "INR",
                            )}
                          </p>
                        </div>

                        <div>
                          <p className="text-xs text-gray-500">Balance Due</p>
                          <p className="mt-1 font-semibold">
                            {formatMoney(
                              invoice.balance_due,
                              invoice.currency || "INR",
                            )}
                          </p>
                        </div>
                      </div>

                      {["issued", "partially_paid"].includes(
                        String(invoice.status),
                      ) &&
                        Number(invoice.balance_due) > 0 && (
                          <button
                            onClick={() => payInvoice(invoice)}
                            disabled={
                              paymentLoading === String(invoice.id) ||
                              !razorpayReady
                            }
                            className="mt-5 rounded-lg bg-blue-600 px-5 py-2 font-medium text-white hover:bg-blue-700 disabled:opacity-50"
                          >
                            {paymentLoading === String(invoice.id)
                              ? "Processing..."
                              : !razorpayReady
                                ? "Loading Payment..."
                                : "Pay Outstanding Balance"}
                          </button>
                        )}
                    </article>
                  );
                })
              )}
            </div>
          )}

          {activeTab === "payments" &&
            renderList(items, "No payment history found.", "created_at")}

          {activeTab !== "profile" && renderPagination()}
        </>
      )}
    </div>
  );
}
