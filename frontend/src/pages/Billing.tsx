import { useCallback, useEffect, useState, type SyntheticEvent } from "react";
import { apiRequest } from "../services/api";
import { useAuth } from "../context/AuthContext";

type LineItem = {
  category: "consultation" | "lab" | "medicine" | "room";
  description: string;
  quantity: number;
  unit_price: number;
};

type Invoice = {
  id: string;
  patient_id: string;
  encounter_id: string | null;
  invoice_number: string;
  line_items: LineItem[];
  subtotal: number;
  discount_amount: number;
  tax_amount: number;
  total_amount: number;
  amount_paid: number;
  balance_due: number;
  currency: string;
  status: "draft" | "issued" | "partially_paid" | "paid" | "cancelled";
  notes: string | null;
  created_at: string;
  updated_at: string;
  finalised_at: string | null;
};

type Payment = {
  id: string;
  hospital_id: string;
  invoice_id: string;
  patient_id: string;
  amount: number;
  currency: string;
  payment_method: "cash" | "razorpay";
  status: "pending" | "completed" | "failed" | "refunded";
  transaction_reference: string | null;
  gateway_order_id?: string | null;
  gateway_payment_id?: string | null;
  created_at: string;
  updated_at: string;
};

const emptyLineItem: LineItem = {
  category: "consultation",
  description: "",
  quantity: 1,
  unit_price: 0,
};

const statuses = ["draft", "issued", "partially_paid", "paid", "cancelled"];

export default function Billing() {
  const { accessToken, refreshAccessToken, user } = useAuth();

  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [selectedInvoice, setSelectedInvoice] = useState<Invoice | null>(null);
  const [payments, setPayments] = useState<Payment[]>([]);
  const [patientId, setPatientId] = useState("");
  const [encounterId, setEncounterId] = useState("");
  const [lineItems, setLineItems] = useState<LineItem[]>([
    { ...emptyLineItem },
  ]);
  const [discount, setDiscount] = useState("0");
  const [tax, setTax] = useState("0");
  const [notes, setNotes] = useState("");
  const [filterStatus, setFilterStatus] = useState("");
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [paymentAmount, setPaymentAmount] = useState("");
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [paymentLoading, setPaymentLoading] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const canManage =
    user?.role === "receptionist" || user?.role === "hospital_admin";

  const canRead = canManage || user?.role === "accountant";

  const canRecordPayment =
    user?.role === "receptionist" || user?.role === "accountant";

  const canViewPayments = canRecordPayment;

  const request = useCallback(async (endpoint: string, options: RequestInit = {}) => {
    return apiRequest(endpoint, {
      ...options,
      accessToken,
      refreshAccessToken,
    });
  }, [accessToken, refreshAccessToken]);

  const loadInvoices = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      const params = new URLSearchParams({
        page: String(page),
        limit: "20",
      });

      if (filterStatus) {
        params.set("status", filterStatus);
      }

      const response = await request(`/billing/invoices?${params}`);

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Unable to load invoices");
      }

      setInvoices(data.invoices || []);
      setTotalPages(data.pagination?.total_pages || 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load invoices");
    } finally {
      setLoading(false);
    }
  }, [page, filterStatus, request]);

  useEffect(() => {
    if (!canRead) return;
    let active = true;
    queueMicrotask(() => {
      if (active) void loadInvoices();
    });
    return () => {
      active = false;
    };
  }, [canRead, loadInvoices]);

  const loadPayments = async (invoiceId: string) => {
    if (!canViewPayments) {
      setPayments([]);
      return;
    }

    try {
      const response = await request(
        `/billing/invoices/${invoiceId}/payments?limit=100&skip=0`,
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Unable to load payment history");
      }

      setPayments(data.payments || []);
    } catch (err) {
      setPayments([]);
      setError(
        err instanceof Error ? err.message : "Unable to load payment history",
      );
    }
  };

  const updateLineItem = (
    index: number,
    field: keyof LineItem,
    value: string,
  ) => {
    setLineItems((current) =>
      current.map((item, itemIndex) => {
        if (itemIndex !== index) return item;

        if (field === "quantity" || field === "unit_price") {
          return { ...item, [field]: Number(value) };
        }

        return { ...item, [field]: value };
      }),
    );
  };

  const addLineItem = () => {
    setLineItems((current) =>
      current.length >= 100 ? current : [...current, { ...emptyLineItem }],
    );
  };

  const removeLineItem = (index: number) => {
    setLineItems((current) =>
      current.filter((_, itemIndex) => itemIndex !== index),
    );
  };

  const createInvoice = async (event: SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaving(true);
    setError("");
    setMessage("");

    try {
      if (!patientId.trim()) {
        throw new Error("Patient ID is required");
      }
      const hasAtMostTwoDecimals = (value: number) =>
        /^\d+(\.\d{1,2})?$/.test(String(value));

      if (
        lineItems.some(
          (item) =>
            !item.description.trim() ||
            item.description.trim().length < 2 ||
            item.description.trim().length > 200 ||
            !Number.isInteger(item.quantity) ||
            item.quantity <= 0 ||
            item.quantity > 10000 ||
            !Number.isFinite(item.unit_price) ||
            item.unit_price < 0 ||
            !hasAtMostTwoDecimals(item.unit_price),
        )
      ) {
        throw new Error("Check all invoice line items");
      }

      const discountValue = Number(discount);
      const taxValue = Number(tax);

      if (
        !Number.isFinite(discountValue) ||
        !Number.isFinite(taxValue) ||
        discountValue < 0 ||
        taxValue < 0
      ) {
        throw new Error("Discount and tax must be valid non-negative amounts");
      }

      if (discountValue > subtotal) {
        throw new Error("Discount cannot exceed subtotal");
      }

      const response = await request("/billing/invoices", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          patient_id: patientId.trim(),
          encounter_id: encounterId.trim() || null,
          line_items: lineItems.map((item) => ({
            ...item,
            description: item.description.trim(),
          })),
          discount_amount: discountValue,
          tax_amount: taxValue,
          notes: notes.trim() || null,
        }),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Unable to create invoice");
      }

      setMessage(`Invoice ${data.invoice_number} created`);
      setPatientId("");
      setEncounterId("");
      setLineItems([{ ...emptyLineItem }]);
      setDiscount("0");
      setTax("0");
      setNotes("");

      if (page !== 1) {
        setPage(1);
      } else {
        await loadInvoices();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to create invoice");
    } finally {
      setSaving(false);
    }
  };

  const loadInvoice = async (invoiceId: string) => {
    setError("");
    setMessage("");
    setPayments([]);

    try {
      const response = await request(`/billing/invoices/${invoiceId}`);
      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Unable to load invoice");
      }

      setSelectedInvoice(data);
      setPaymentAmount(String(data.balance_due || ""));
      await loadPayments(invoiceId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load invoice");
    }
  };

  const updateInvoice = async (event: SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();

    if (!selectedInvoice) return;

    setSaving(true);
    setError("");
    setMessage("");

    try {
      const response = await request(
        `/billing/invoices/${selectedInvoice.id}`,
        {
          method: "PUT",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            discount_amount: selectedInvoice.discount_amount,
            tax_amount: selectedInvoice.tax_amount,
            notes: selectedInvoice.notes ?? "",
          }),
        },
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Unable to update invoice");
      }

      setSelectedInvoice(data);
      setMessage("Draft invoice updated");
      await loadInvoices();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to update invoice");
    } finally {
      setSaving(false);
    }
  };

  const finaliseInvoice = async (invoiceId: string) => {
    if (!window.confirm("Are you sure you want to finalise this invoice?")) {
      return;
    }

    setSaving(true);
    setError("");
    setMessage("");

    try {
      const response = await request(
        `/billing/invoices/${invoiceId}/finalise`,
        {
          method: "PATCH",
        },
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Unable to finalise invoice");
      }

      setSelectedInvoice(data);
      setMessage("Invoice finalised successfully");
      await loadInvoices();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to finalise invoice",
      );
    } finally {
      setSaving(false);
    }
  };

  const recordCashPayment = async (event: SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();

    if (!selectedInvoice) return;

    const amount = Number(paymentAmount);

    if (
      !Number.isFinite(amount) ||
      amount <= 0 ||
      Math.round(amount * 100) !== amount * 100
    ) {
      setError("Enter a valid payment amount");
      return;
    }

    if (amount > selectedInvoice.balance_due) {
      setError("Payment cannot exceed the outstanding balance");
      return;
    }

    setPaymentLoading(true);
    setError("");
    setMessage("");

    try {
      const response = await request(
        `/billing/invoices/${selectedInvoice.id}/payments`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            amount,
            payment_method: "cash",
          }),
        },
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Unable to record payment");
      }

      setMessage("Cash payment recorded successfully");
      await loadInvoice(selectedInvoice.id);
      await loadInvoices();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to record payment");
    } finally {
      setPaymentLoading(false);
    }
  };

  const formatMoney = (amount: number, currency = "INR") =>
    new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency,
    }).format(amount);

  const subtotal = lineItems.reduce(
    (total, item) => total + item.quantity * item.unit_price,
    0,
  );

  const estimatedTotal = subtotal - Number(discount || 0) + Number(tax || 0);

  if (!canRead) {
    return (
      <div className="p-8 text-red-600">
        You do not have permission to access billing.
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl space-y-8 p-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Billing Management</h1>
        <p className="mt-1 text-sm text-gray-500">
          Manage hospital invoices and billing records
        </p>
      </div>

      {error && (
        <div className="rounded-lg bg-red-50 p-3 text-red-700">{error}</div>
      )}

      {message && (
        <div className="rounded-lg bg-green-50 p-3 text-green-700">
          {message}
        </div>
      )}

      {canManage && (
        <section className="rounded-xl border bg-white p-6 shadow-sm">
          <h2 className="mb-5 text-lg font-semibold">Create Invoice</h2>

          <form onSubmit={createInvoice} className="space-y-5">
            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <label className="mb-1 block text-sm font-medium">
                  Patient ID
                </label>
                <input
                  value={patientId}
                  onChange={(event) => setPatientId(event.target.value)}
                  required
                  className="w-full rounded-lg border p-3"
                  placeholder="Patient ObjectId"
                />
              </div>

              <div>
                <label className="mb-1 block text-sm font-medium">
                  Encounter ID
                </label>
                <input
                  value={encounterId}
                  onChange={(event) => setEncounterId(event.target.value)}
                  className="w-full rounded-lg border p-3"
                  placeholder="Optional encounter ObjectId"
                />
              </div>
            </div>

            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="font-semibold">Invoice Items</h3>
                <button
                  type="button"
                  onClick={addLineItem}
                  className="rounded-lg bg-blue-600 px-4 py-2 text-sm text-white"
                >
                  Add Item
                </button>
              </div>

              {lineItems.map((item, index) => (
                <div
                  key={index}
                  className="grid gap-3 rounded-lg border p-4 md:grid-cols-5"
                >
                  <select
                    value={item.category}
                    onChange={(event) =>
                      updateLineItem(index, "category", event.target.value)
                    }
                    className="rounded-lg border p-2"
                  >
                    <option value="consultation">Consultation</option>
                    <option value="lab">Lab</option>
                    <option value="medicine">Medicine</option>
                    <option value="room">Room</option>
                  </select>

                  <input
                    value={item.description}
                    onChange={(event) =>
                      updateLineItem(index, "description", event.target.value)
                    }
                    required
                    minLength={2}
                    maxLength={200}
                    placeholder="Description"
                    className="rounded-lg border p-2"
                  />

                  <input
                    type="number"
                    min="1"
                    max="10000"
                    step="1"
                    value={item.quantity}
                    onChange={(event) =>
                      updateLineItem(index, "quantity", event.target.value)
                    }
                    required
                    className="rounded-lg border p-2"
                    placeholder="Quantity"
                  />

                  <input
                    type="number"
                    min="0"
                    step="0.01"
                    value={item.unit_price}
                    onChange={(event) =>
                      updateLineItem(index, "unit_price", event.target.value)
                    }
                    required
                    className="rounded-lg border p-2"
                    placeholder="Unit price"
                  />

                  <button
                    type="button"
                    disabled={lineItems.length === 1}
                    onClick={() => removeLineItem(index)}
                    className="rounded-lg bg-red-50 px-3 py-2 text-red-700 disabled:opacity-40"
                  >
                    Remove
                  </button>

                  <p className="text-sm text-gray-500 md:col-span-5">
                    Line total: {formatMoney(item.quantity * item.unit_price)}
                  </p>
                </div>
              ))}
            </div>

            <div className="grid gap-4 md:grid-cols-3">
              <div>
                <label className="mb-1 block text-sm font-medium">
                  Discount
                </label>
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  value={discount}
                  onChange={(event) => setDiscount(event.target.value)}
                  className="w-full rounded-lg border p-3"
                />
              </div>

              <div>
                <label className="mb-1 block text-sm font-medium">Tax</label>
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  value={tax}
                  onChange={(event) => setTax(event.target.value)}
                  className="w-full rounded-lg border p-3"
                />
              </div>

              <div>
                <label className="mb-1 block text-sm font-medium">
                  Estimated Total
                </label>
                <div className="rounded-lg bg-gray-100 p-3 font-semibold">
                  {formatMoney(estimatedTotal)}
                </div>
              </div>
            </div>

            <div>
              <label className="mb-1 block text-sm font-medium">Notes</label>
              <textarea
                value={notes}
                onChange={(event) => setNotes(event.target.value)}
                maxLength={1000}
                rows={3}
                className="w-full rounded-lg border p-3"
              />
            </div>

            <button
              type="submit"
              disabled={saving}
              className="rounded-lg bg-blue-600 px-6 py-3 font-medium text-white disabled:opacity-50"
            >
              {saving ? "Creating..." : "Create Draft Invoice"}
            </button>
          </form>
        </section>
      )}

      <section className="rounded-xl border bg-white p-6 shadow-sm">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-semibold">Invoices</h2>

          <select
            value={filterStatus}
            onChange={(event) => {
              setPage(1);
              setFilterStatus(event.target.value);
            }}
            className="rounded-lg border p-2"
          >
            <option value="">All statuses</option>
            {statuses.map((status) => (
              <option key={status} value={status}>
                {status.replaceAll("_", " ")}
              </option>
            ))}
          </select>
        </div>

        {loading ? (
          <p className="text-gray-500">Loading invoices...</p>
        ) : invoices.length === 0 ? (
          <p className="text-gray-500">No invoices found.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[750px] text-left text-sm">
              <thead>
                <tr className="border-b text-gray-500">
                  <th className="p-3">Invoice</th>
                  <th className="p-3">Patient ID</th>
                  <th className="p-3">Total</th>
                  <th className="p-3">Balance</th>
                  <th className="p-3">Status</th>
                  <th className="p-3">Action</th>
                </tr>
              </thead>
              <tbody>
                {invoices.map((invoice) => (
                  <tr key={invoice.id} className="border-b">
                    <td className="p-3 font-medium">
                      {invoice.invoice_number}
                    </td>
                    <td className="p-3">{invoice.patient_id}</td>
                    <td className="p-3">
                      {formatMoney(invoice.total_amount, invoice.currency)}
                    </td>
                    <td className="p-3">
                      {formatMoney(invoice.balance_due, invoice.currency)}
                    </td>
                    <td className="p-3 capitalize">
                      {invoice.status.replaceAll("_", " ")}
                    </td>
                    <td className="space-x-2 p-3">
                      <button
                        onClick={() => loadInvoice(invoice.id)}
                        className="text-blue-600 hover:underline"
                      >
                        View
                      </button>
                      {canManage && invoice.status === "draft" && (
                        <button
                          onClick={() => finaliseInvoice(invoice.id)}
                          disabled={saving}
                          className="text-green-700 hover:underline"
                        >
                          Finalise
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="mt-5 flex items-center justify-between">
          <button
            disabled={page <= 1 || loading}
            onClick={() => setPage((current) => current - 1)}
            className="rounded-lg border px-4 py-2 disabled:opacity-40"
          >
            Previous
          </button>

          <span className="text-sm text-gray-500">
            Page {page} of {totalPages}
          </span>

          <button
            disabled={page >= totalPages || loading}
            onClick={() => setPage((current) => current + 1)}
            className="rounded-lg border px-4 py-2 disabled:opacity-40"
          >
            Next
          </button>
        </div>
      </section>

      {selectedInvoice && (
        <section className="rounded-xl border bg-white p-6 shadow-sm">
          <div className="mb-5 flex items-center justify-between">
            <h2 className="text-lg font-semibold">Invoice Details</h2>
            <button
              onClick={() => {
                setSelectedInvoice(null);
                setPayments([]);
              }}
              className="text-gray-500 hover:text-gray-900"
            >
              Close
            </button>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <p>
              <strong>Invoice:</strong> {selectedInvoice.invoice_number}
            </p>
            <p>
              <strong>Status:</strong>{" "}
              {selectedInvoice.status.replaceAll("_", " ")}
            </p>
            <p>
              <strong>Patient ID:</strong> {selectedInvoice.patient_id}
            </p>
            <p>
              <strong>Encounter ID:</strong>{" "}
              {selectedInvoice.encounter_id || "Not linked"}
            </p>
          </div>

          <div className="mt-5 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b text-gray-500">
                  <th className="p-2">Category</th>
                  <th className="p-2">Description</th>
                  <th className="p-2">Quantity</th>
                  <th className="p-2">Unit Price</th>
                  <th className="p-2">Total</th>
                </tr>
              </thead>
              <tbody>
                {selectedInvoice.line_items.map((item, index) => (
                  <tr key={index} className="border-b">
                    <td className="p-2 capitalize">{item.category}</td>
                    <td className="p-2">{item.description}</td>
                    <td className="p-2">{item.quantity}</td>
                    <td className="p-2">
                      {formatMoney(item.unit_price, selectedInvoice.currency)}
                    </td>
                    <td className="p-2">
                      {formatMoney(
                        item.quantity * item.unit_price,
                        selectedInvoice.currency,
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="mt-5 ml-auto max-w-sm space-y-2 text-sm">
            <p className="flex justify-between">
              Subtotal{" "}
              <strong>
                {formatMoney(
                  selectedInvoice.subtotal,
                  selectedInvoice.currency,
                )}
              </strong>
            </p>
            <p className="flex justify-between">
              Discount{" "}
              <strong>
                {formatMoney(
                  selectedInvoice.discount_amount,
                  selectedInvoice.currency,
                )}
              </strong>
            </p>
            <p className="flex justify-between">
              Tax{" "}
              <strong>
                {formatMoney(
                  selectedInvoice.tax_amount,
                  selectedInvoice.currency,
                )}
              </strong>
            </p>
            <p className="flex justify-between border-t pt-2 text-base">
              Total{" "}
              <strong>
                {formatMoney(
                  selectedInvoice.total_amount,
                  selectedInvoice.currency,
                )}
              </strong>
            </p>
            <p className="flex justify-between">
              Amount Paid{" "}
              <strong>
                {formatMoney(
                  selectedInvoice.amount_paid,
                  selectedInvoice.currency,
                )}
              </strong>
            </p>
            <p className="flex justify-between">
              Balance Due{" "}
              <strong>
                {formatMoney(
                  selectedInvoice.balance_due,
                  selectedInvoice.currency,
                )}
              </strong>
            </p>
          </div>

          {canViewPayments && (
            <div className="mt-8">
              <h3 className="mb-4 font-semibold">Payment History</h3>

              {payments.length === 0 ? (
                <p className="text-sm text-gray-500">
                  No payments recorded for this invoice.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[650px] text-left text-sm">
                    <thead>
                      <tr className="border-b text-gray-500">
                        <th className="p-3">Date</th>
                        <th className="p-3">Method</th>
                        <th className="p-3">Amount</th>
                        <th className="p-3">Reference</th>
                        <th className="p-3">Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {payments.map((payment) => (
                        <tr key={payment.id} className="border-b">
                          <td className="p-3">
                            {new Date(payment.created_at).toLocaleString()}
                          </td>
                          <td className="p-3 capitalize">
                            {payment.payment_method}
                          </td>
                          <td className="p-3">
                            {formatMoney(payment.amount, payment.currency)}
                          </td>
                          <td className="p-3">
                            {payment.transaction_reference || "—"}
                          </td>
                          <td className="p-3 capitalize">{payment.status}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          {canRecordPayment &&
            ["issued", "partially_paid"].includes(selectedInvoice.status) &&
            selectedInvoice.balance_due > 0 && (
              <form
                onSubmit={recordCashPayment}
                className="mt-8 rounded-lg border p-5"
              >
                <h3 className="mb-4 font-semibold">Record Cash Payment</h3>

                <div className="mb-4 grid gap-4 md:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-sm font-medium">
                      Payment Amount
                    </label>
                    <input
                      type="number"
                      min="0.01"
                      max={selectedInvoice.balance_due}
                      step="0.01"
                      value={paymentAmount}
                      onChange={(event) => setPaymentAmount(event.target.value)}
                      required
                      className="w-full rounded-lg border p-3"
                    />
                  </div>

                  <div>
                    <label className="mb-1 block text-sm font-medium">
                      Outstanding Balance
                    </label>
                    <div className="rounded-lg bg-gray-100 p-3 font-semibold">
                      {formatMoney(
                        selectedInvoice.balance_due,
                        selectedInvoice.currency,
                      )}
                    </div>
                  </div>
                </div>

                <button
                  type="submit"
                  disabled={paymentLoading || saving}
                  className="rounded-lg bg-green-600 px-5 py-3 font-medium text-white disabled:opacity-50"
                >
                  {paymentLoading ? "Recording..." : "Record Cash Payment"}
                </button>
              </form>
            )}

          {canManage && selectedInvoice.status === "draft" && (
            <form onSubmit={updateInvoice} className="mt-6 space-y-4">
              <h3 className="font-semibold">Update Draft</h3>

              <div className="grid gap-4 md:grid-cols-2">
                <div>
                  <label className="mb-1 block text-sm font-medium">
                    Discount
                  </label>
                  <input
                    type="number"
                    min="0"
                    step="0.01"
                    value={selectedInvoice.discount_amount}
                    onChange={(event) =>
                      setSelectedInvoice({
                        ...selectedInvoice,
                        discount_amount: Number(event.target.value),
                      })
                    }
                    className="w-full rounded-lg border p-3"
                  />
                </div>

                <div>
                  <label className="mb-1 block text-sm font-medium">Tax</label>
                  <input
                    type="number"
                    min="0"
                    step="0.01"
                    value={selectedInvoice.tax_amount}
                    onChange={(event) =>
                      setSelectedInvoice({
                        ...selectedInvoice,
                        tax_amount: Number(event.target.value),
                      })
                    }
                    className="w-full rounded-lg border p-3"
                  />
                </div>
              </div>

              <div>
                <label className="mb-1 block text-sm font-medium">Notes</label>
                <textarea
                  value={selectedInvoice.notes || ""}
                  onChange={(event) =>
                    setSelectedInvoice({
                      ...selectedInvoice,
                      notes: event.target.value,
                    })
                  }
                  maxLength={1000}
                  rows={3}
                  className="w-full rounded-lg border p-3"
                />
              </div>

              <button
                type="submit"
                disabled={saving}
                className="rounded-lg bg-blue-600 px-5 py-3 text-white disabled:opacity-50"
              >
                {saving ? "Saving..." : "Save Draft Changes"}
              </button>
            </form>
          )}

          {canManage && selectedInvoice.status === "draft" && (
            <button
              onClick={() => finaliseInvoice(selectedInvoice.id)}
              disabled={saving}
              className="mt-4 rounded-lg bg-green-600 px-5 py-3 text-white disabled:opacity-50"
            >
              Finalise Invoice
            </button>
          )}
        </section>
      )}
    </div>
  );
}
