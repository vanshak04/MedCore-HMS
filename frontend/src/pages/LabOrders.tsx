import { useCallback, useEffect, useState, type SyntheticEvent } from "react";
import { apiRequest } from "../services/api";
import { useAuth } from "../context/AuthContext";

type LabTest = {
  test_name: string;
  instructions: string | null;
  result: string | null;
  unit: string | null;
  reference_range: string | null;
  interpretation: "normal" | "abnormal" | "critical" | null;
  result_entered_at: string | null;
};

type LabOrder = {
  id: string;
  patient_id: string;
  encounter_id: string;
  doctor_id: string;
  tests: LabTest[];
  clinical_notes: string | null;
  priority: "routine" | "urgent" | "stat";
  status: "pending" | "in_progress" | "completed" | "approved" | "cancelled";
  approved_by: string | null;
  approved_at: string | null;
  created_at: string;
  updated_at: string;
};

type TestForm = {
  test_name: string;
  instructions: string;
};

const initialTest: TestForm = {
  test_name: "",
  instructions: "",
};

const statusStyles: Record<string, string> = {
  pending: "bg-yellow-100 text-yellow-800",
  in_progress: "bg-blue-100 text-blue-800",
  completed: "bg-green-100 text-green-800",
  approved: "bg-emerald-100 text-emerald-800",
  cancelled: "bg-red-100 text-red-800",
};

export default function LabOrders() {
  const { user, accessToken, refreshAccessToken } = useAuth();

  const [orders, setOrders] = useState<LabOrder[]>([]);
  const [selectedOrder, setSelectedOrder] = useState<LabOrder | null>(null);
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [filter, setFilter] = useState("");
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const [patientId, setPatientId] = useState("");
  const [encounterId, setEncounterId] = useState("");
  const [priority, setPriority] = useState<"routine" | "urgent" | "stat">(
    "routine",
  );
  const [clinicalNotes, setClinicalNotes] = useState("");
  const [tests, setTests] = useState<TestForm[]>([{ ...initialTest }]);

  const [resultIndex, setResultIndex] = useState(0);
  const [result, setResult] = useState("");
  const [unit, setUnit] = useState("");
  const [referenceRange, setReferenceRange] = useState("");
  const [interpretation, setInterpretation] = useState("");

  const isDoctor = user?.role === "doctor";
  const isLabTechnician = user?.role === "lab_technician";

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

  const readResponse = async (response: Response) => {
    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
      throw new Error(data.detail || "Request failed");
    }

    return data;
  };

  const loadOrders = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      const params = new URLSearchParams({
        page: String(page),
        limit: "20",
      });

      if (filter) {
        params.set("order_status", filter);
      }

      const response = await request(`/lab-orders/?${params.toString()}`);
      const data = await readResponse(response);

      setOrders(Array.isArray(data.items) ? data.items : []);
      setTotal(data.total || 0);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load lab orders",
      );
    } finally {
      setLoading(false);
    }
  }, [request, page, filter]);

  useEffect(() => {
    let active = true;
    queueMicrotask(() => {
      if (active) void loadOrders();
    });
    return () => {
      active = false;
    };
  }, [loadOrders]);

  const loadOrder = async (orderId: string) => {
    setError("");
    setMessage("");

    try {
      const response = await request(`/lab-orders/${orderId}`);
      const data = await readResponse(response);
      setSelectedOrder(data);
      const nextResultIndex = Array.isArray(data.tests)
        ? data.tests.findIndex((test: LabTest) => test.result === null)
        : -1;
      setResultIndex(nextResultIndex >= 0 ? nextResultIndex : 0);
      setResult("");
      setUnit("");
      setReferenceRange("");
      setInterpretation("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load lab order");
    }
  };

  const updateTest = (index: number, field: keyof TestForm, value: string) => {
    setTests((current) =>
      current.map((test, i) =>
        i === index ? { ...test, [field]: value } : test,
      ),
    );
  };

  const addTest = () => {
    setTests((current) => [...current, { ...initialTest }]);
  };

  const removeTest = (index: number) => {
    setTests((current) => current.filter((_, i) => i !== index));
  };

  const createOrder = async (event: SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError("");
    setMessage("");

    if (!patientId.trim() || !encounterId.trim()) {
      setError("Patient ID and encounter ID are required");
      return;
    }

    if (tests.some((test) => test.test_name.trim().length < 2)) {
      setError("Every test must have a valid test name");
      return;
    }

    const names = tests.map((test) => test.test_name.trim().toLowerCase());

    if (new Set(names).size !== names.length) {
      setError("Duplicate test names are not allowed");
      return;
    }

    setSaving(true);

    try {
      const response = await request("/lab-orders/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          patient_id: patientId.trim(),
          encounter_id: encounterId.trim(),
          priority,
          clinical_notes: clinicalNotes.trim() || null,
          tests: tests.map((test) => ({
            test_name: test.test_name.trim(),
            instructions: test.instructions.trim() || null,
          })),
        }),
      });

      const data = await readResponse(response);

      setMessage("Lab order created successfully");
      setPatientId("");
      setEncounterId("");
      setPriority("routine");
      setClinicalNotes("");
      setTests([{ ...initialTest }]);
      setSelectedOrder(data);
      await loadOrders();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to create lab order",
      );
    } finally {
      setSaving(false);
    }
  };

  const performAction = async (
    orderId: string,
    action: "start" | "approve" | "cancel",
  ) => {
    setError("");
    setMessage("");
    setSaving(true);

    try {
      const response = await request(`/lab-orders/${orderId}/${action}`, {
        method: "PATCH",
      });

      const data = await readResponse(response);

      setSelectedOrder(data);
      setMessage(
        `Lab order ${action === "start" ? "started" : action === "approve" ? "approved" : "cancelled"} successfully`,
      );
      await loadOrders();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed");
    } finally {
      setSaving(false);
    }
  };

  const submitResult = async (event: SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();

    if (!selectedOrder) return;

    if (!result.trim()) {
      setError("Enter the test result");
      return;
    }

    setError("");
    setMessage("");
    setSaving(true);

    try {
      const response = await request(
        `/lab-orders/${selectedOrder.id}/results`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            test_index: resultIndex,
            result: result.trim(),
            unit: unit.trim() || null,
            reference_range: referenceRange.trim() || null,
            interpretation: interpretation || null,
          }),
        },
      );

      const data = await readResponse(response);

      setSelectedOrder(data);
      const nextResultIndex = Array.isArray(data.tests)
        ? data.tests.findIndex((test: LabTest) => test.result === null)
        : -1;
      setResultIndex(nextResultIndex >= 0 ? nextResultIndex : 0);
      setResult("");
      setUnit("");
      setReferenceRange("");
      setInterpretation("");
      setMessage("Lab result recorded successfully");
      await loadOrders();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to record result");
    } finally {
      setSaving(false);
    }
  };

  if (!isDoctor && !isLabTechnician) {
    return (
      <div className="rounded-lg border bg-white p-6">
        You do not have permission to access lab orders.
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">
          Laboratory Management
        </h1>
        <p className="mt-1 text-sm text-gray-500">
          Create lab orders, process tests, and manage reports.
        </p>
      </div>

      {error && (
        <div className="rounded-lg bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {message && (
        <div className="rounded-lg bg-green-50 p-3 text-sm text-green-700">
          {message}
        </div>
      )}

      {isDoctor && (
        <section className="rounded-xl border bg-white p-6 shadow-sm">
          <h2 className="mb-5 text-lg font-semibold">Create Lab Order</h2>

          <form onSubmit={createOrder} className="space-y-5">
            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <label className="mb-1 block text-sm font-medium">
                  Patient ID
                </label>
                <input
                  value={patientId}
                  onChange={(event) => setPatientId(event.target.value)}
                  required
                  className="w-full rounded-lg border px-3 py-2"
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
                  required
                  className="w-full rounded-lg border px-3 py-2"
                  placeholder="Encounter ObjectId"
                />
              </div>

              <div>
                <label className="mb-1 block text-sm font-medium">
                  Priority
                </label>
                <select
                  value={priority}
                  onChange={(event) =>
                    setPriority(
                      event.target.value as "routine" | "urgent" | "stat",
                    )
                  }
                  className="w-full rounded-lg border px-3 py-2"
                >
                  <option value="routine">Routine</option>
                  <option value="urgent">Urgent</option>
                  <option value="stat">Stat</option>
                </select>
              </div>

              <div>
                <label className="mb-1 block text-sm font-medium">
                  Clinical Notes
                </label>
                <input
                  value={clinicalNotes}
                  onChange={(event) => setClinicalNotes(event.target.value)}
                  maxLength={2000}
                  className="w-full rounded-lg border px-3 py-2"
                  placeholder="Optional clinical notes"
                />
              </div>
            </div>

            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="font-semibold">Requested Tests</h3>
                <button
                  type="button"
                  onClick={addTest}
                  disabled={tests.length >= 50}
                  className="rounded-lg border px-3 py-2 text-sm hover:bg-gray-50 disabled:opacity-50"
                >
                  Add Test
                </button>
              </div>

              {tests.map((test, index) => (
                <div
                  key={index}
                  className="grid gap-3 rounded-lg border p-4 md:grid-cols-[1fr_1fr_auto]"
                >
                  <input
                    value={test.test_name}
                    onChange={(event) =>
                      updateTest(index, "test_name", event.target.value)
                    }
                    required
                    minLength={2}
                    maxLength={150}
                    placeholder="Test name"
                    className="rounded-lg border px-3 py-2"
                  />

                  <input
                    value={test.instructions}
                    onChange={(event) =>
                      updateTest(index, "instructions", event.target.value)
                    }
                    maxLength={500}
                    placeholder="Instructions (optional)"
                    className="rounded-lg border px-3 py-2"
                  />

                  <button
                    type="button"
                    onClick={() => removeTest(index)}
                    disabled={tests.length === 1}
                    className="rounded-lg border px-3 py-2 text-red-600 disabled:opacity-40"
                  >
                    Remove
                  </button>
                </div>
              ))}
            </div>

            <button
              type="submit"
              disabled={saving}
              className="rounded-lg bg-blue-600 px-5 py-3 font-medium text-white hover:bg-blue-700 disabled:opacity-50"
            >
              {saving ? "Creating..." : "Create Lab Order"}
            </button>
          </form>
        </section>
      )}

      <section className="rounded-xl border bg-white p-6 shadow-sm">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-semibold">Lab Orders</h2>

          <div className="flex gap-2">
            <select
              value={filter}
              onChange={(event) => {
                setPage(1);
                setFilter(event.target.value);
                setSelectedOrder(null);
              }}
              className="rounded-lg border px-3 py-2 text-sm"
            >
              <option value="">All statuses</option>
              <option value="pending">Pending</option>
              <option value="in_progress">In Progress</option>
              <option value="completed">Completed</option>
              <option value="approved">Approved</option>
              <option value="cancelled">Cancelled</option>
            </select>

            <button
              onClick={loadOrders}
              className="rounded-lg border px-3 py-2 text-sm hover:bg-gray-50"
            >
              Refresh
            </button>
          </div>
        </div>

        {loading ? (
          <p className="text-sm text-gray-500">Loading lab orders...</p>
        ) : orders.length === 0 ? (
          <p className="text-sm text-gray-500">No lab orders found.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b text-gray-500">
                  <th className="p-3">Order ID</th>
                  <th className="p-3">Patient ID</th>
                  <th className="p-3">Tests</th>
                  <th className="p-3">Priority</th>
                  <th className="p-3">Status</th>
                  <th className="p-3">Action</th>
                </tr>
              </thead>
              <tbody>
                {orders.map((order) => (
                  <tr key={order.id} className="border-b">
                    <td className="p-3 font-mono text-xs">{order.id}</td>
                    <td className="p-3 font-mono text-xs">
                      {order.patient_id}
                    </td>
                    <td className="p-3">{order.tests.length}</td>
                    <td className="p-3 capitalize">{order.priority}</td>
                    <td className="p-3">
                      <span
                        className={`rounded-full px-2 py-1 text-xs font-medium ${statusStyles[order.status] || "bg-gray-100 text-gray-700"}`}
                      >
                        {order.status.replace("_", " ")}
                      </span>
                    </td>
                    <td className="p-3">
                      <button
                        onClick={() => loadOrder(order.id)}
                        className="font-medium text-blue-600 hover:underline"
                      >
                        View
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="mt-5 flex items-center justify-between">
          <span className="text-sm text-gray-500">{total} total orders</span>
          <div className="flex gap-2">
            <button
              disabled={page <= 1}
              onClick={() => setPage((current) => current - 1)}
              className="rounded-lg border px-3 py-2 text-sm disabled:opacity-40"
            >
              Previous
            </button>
            <span className="px-2 py-2 text-sm">Page {page}</span>
            <button
              disabled={page * 20 >= total}
              onClick={() => setPage((current) => current + 1)}
              className="rounded-lg border px-3 py-2 text-sm disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      </section>

      {selectedOrder && (
        <section className="space-y-5 rounded-xl border bg-white p-6 shadow-sm">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold">Lab Order Details</h2>
              <p className="mt-1 break-all font-mono text-xs text-gray-500">
                {selectedOrder.id}
              </p>
            </div>
            <button
              onClick={() => setSelectedOrder(null)}
              className="rounded-lg border px-3 py-2 text-sm"
            >
              Close
            </button>
          </div>

          <div className="grid gap-3 text-sm md:grid-cols-2">
            <p>
              <strong>Patient:</strong> {selectedOrder.patient_id}
            </p>
            <p>
              <strong>Encounter:</strong> {selectedOrder.encounter_id}
            </p>
            <p>
              <strong>Priority:</strong> {selectedOrder.priority}
            </p>
            <p>
              <strong>Status:</strong> {selectedOrder.status.replace("_", " ")}
            </p>
            <p className="md:col-span-2">
              <strong>Clinical notes:</strong>{" "}
              {selectedOrder.clinical_notes || "None"}
            </p>
          </div>

          <div className="space-y-3">
            <h3 className="font-semibold">Test Results</h3>

            {selectedOrder.tests.map((test, index) => (
              <div key={index} className="rounded-lg border p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h4 className="font-medium">{test.test_name}</h4>
                  <span className="text-xs text-gray-500">
                    Test {index + 1}
                  </span>
                </div>

                {test.instructions && (
                  <p className="mt-1 text-sm text-gray-500">
                    Instructions: {test.instructions}
                  </p>
                )}

                {test.result !== null ? (
                  <div className="mt-3 space-y-1 text-sm">
                    <p>
                      <strong>Result:</strong> {test.result}
                    </p>
                    <p>
                      <strong>Unit:</strong> {test.unit || "Not specified"}
                    </p>
                    <p>
                      <strong>Reference range:</strong>{" "}
                      {test.reference_range || "Not specified"}
                    </p>
                    <p>
                      <strong>Interpretation:</strong>{" "}
                      {test.interpretation || "Not specified"}
                    </p>
                    <p className="text-xs text-gray-500">
                      Entered:{" "}
                      {test.result_entered_at
                        ? new Date(test.result_entered_at).toLocaleString()
                        : "Unknown"}
                    </p>
                  </div>
                ) : (
                  <p className="mt-2 text-sm text-yellow-700">
                    Result not entered
                  </p>
                )}
              </div>
            ))}
          </div>

          {isLabTechnician && selectedOrder.status === "pending" && (
            <button
              onClick={() => performAction(selectedOrder.id, "start")}
              disabled={saving}
              className="rounded-lg bg-blue-600 px-5 py-2 text-white disabled:opacity-50"
            >
              Start Processing
            </button>
          )}

          {isLabTechnician && selectedOrder.status === "in_progress" && (
            <form
              onSubmit={submitResult}
              className="space-y-4 rounded-lg border p-4"
            >
              <h3 className="font-semibold">Enter Test Result</h3>

              <div>
                <label className="mb-1 block text-sm font-medium">Test</label>
                <select
                  value={resultIndex}
                  onChange={(event) =>
                    setResultIndex(Number(event.target.value))
                  }
                  className="w-full rounded-lg border px-3 py-2"
                >
                  {selectedOrder.tests.map((test, index) => (
                    <option
                      key={index}
                      value={index}
                      disabled={test.result !== null}
                    >
                      {test.test_name}
                      {test.result !== null ? " (Result entered)" : ""}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="mb-1 block text-sm font-medium">Result</label>
                <textarea
                  value={result}
                  onChange={(event) => setResult(event.target.value)}
                  required
                  maxLength={5000}
                  rows={3}
                  className="w-full rounded-lg border px-3 py-2"
                />
              </div>

              <div className="grid gap-3 md:grid-cols-3">
                <div>
                  <label className="mb-1 block text-sm font-medium">Unit</label>
                  <input
                    value={unit}
                    onChange={(event) => setUnit(event.target.value)}
                    maxLength={50}
                    className="w-full rounded-lg border px-3 py-2"
                  />
                </div>

                <div>
                  <label className="mb-1 block text-sm font-medium">
                    Reference Range
                  </label>
                  <input
                    value={referenceRange}
                    onChange={(event) => setReferenceRange(event.target.value)}
                    maxLength={100}
                    className="w-full rounded-lg border px-3 py-2"
                  />
                </div>

                <div>
                  <label className="mb-1 block text-sm font-medium">
                    Interpretation
                  </label>
                  <select
                    value={interpretation}
                    onChange={(event) => setInterpretation(event.target.value)}
                    className="w-full rounded-lg border px-3 py-2"
                  >
                    <option value="">Not specified</option>
                    <option value="normal">Normal</option>
                    <option value="abnormal">Abnormal</option>
                    <option value="critical">Critical</option>
                  </select>
                </div>
              </div>

              <button
                type="submit"
                disabled={
                  saving ||
                  !selectedOrder.tests.some((test) => test.result === null) ||
                  selectedOrder.tests[resultIndex]?.result !== null
                }
                className="rounded-lg bg-blue-600 px-5 py-2 text-white disabled:opacity-50"
              >
                {saving ? "Saving..." : "Save Result"}
              </button>
            </form>
          )}

          {isLabTechnician && selectedOrder.status === "completed" && (
            <button
              onClick={() => performAction(selectedOrder.id, "approve")}
              disabled={saving}
              className="rounded-lg bg-green-600 px-5 py-2 text-white disabled:opacity-50"
            >
              Approve Lab Report
            </button>
          )}

          {isDoctor && selectedOrder.status === "pending" && (
            <button
              onClick={() => performAction(selectedOrder.id, "cancel")}
              disabled={saving}
              className="rounded-lg bg-red-600 px-5 py-2 text-white disabled:opacity-50"
            >
              Cancel Lab Order
            </button>
          )}

          {selectedOrder.status === "approved" && (
            <p className="rounded-lg bg-green-50 p-3 text-sm text-green-700">
              This lab report has been approved.
            </p>
          )}
        </section>
      )}
    </div>
  );
}
