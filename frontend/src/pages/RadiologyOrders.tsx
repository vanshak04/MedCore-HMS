import { useCallback, useEffect, useState, type SyntheticEvent } from "react";
import { apiRequest } from "../services/api";
import { useAuth } from "../context/AuthContext";

type RadiologyReport = {
  findings: string;
  impression: string;
  recommendations: string | null;
  created_by: string;
  created_at: string;
  approved_by: string | null;
  approved_at: string | null;
};

type RadiologyOrder = {
  id: string;
  patient_id: string;
  encounter_id: string;
  doctor_id: string;
  imaging_type: string;
  body_part: string;
  clinical_indication: string;
  priority: "routine" | "urgent" | "stat";
  contrast_required: boolean;
  special_instructions: string | null;
  status:
    | "pending"
    | "scheduled"
    | "in_progress"
    | "completed"
    | "reported"
    | "approved"
    | "cancelled";
  report: RadiologyReport | null;
  created_at: string;
  updated_at: string;
};

const statusStyles: Record<string, string> = {
  pending: "bg-yellow-100 text-yellow-800",
  scheduled: "bg-purple-100 text-purple-800",
  in_progress: "bg-blue-100 text-blue-800",
  completed: "bg-green-100 text-green-800",
  reported: "bg-indigo-100 text-indigo-800",
  approved: "bg-emerald-100 text-emerald-800",
  cancelled: "bg-red-100 text-red-800",
};

export default function RadiologyOrders() {
  const { user, accessToken, refreshAccessToken } = useAuth();

  const [orders, setOrders] = useState<RadiologyOrder[]>([]);
  const [selectedOrder, setSelectedOrder] = useState<RadiologyOrder | null>(
    null,
  );
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [filter, setFilter] = useState("");
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const [patientId, setPatientId] = useState("");
  const [encounterId, setEncounterId] = useState("");
  const [imagingType, setImagingType] = useState("X-ray");
  const [bodyPart, setBodyPart] = useState("");
  const [clinicalIndication, setClinicalIndication] = useState("");
  const [priority, setPriority] = useState<"routine" | "urgent" | "stat">(
    "routine",
  );
  const [contrastRequired, setContrastRequired] = useState(false);
  const [specialInstructions, setSpecialInstructions] = useState("");

  const [findings, setFindings] = useState("");
  const [impression, setImpression] = useState("");
  const [recommendations, setRecommendations] = useState("");

  const isDoctor = user?.role === "doctor";
  const isTechnician = user?.role === "radiology_technician";
  const isRadiologist = user?.role === "radiologist";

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

      const response = await request(`/radiology-orders/?${params.toString()}`);
      const data = await readResponse(response);

      setOrders(data.items || []);
      setTotal(data.total || 0);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load radiology orders",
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
      const response = await request(`/radiology-orders/${orderId}`);
      const data = await readResponse(response);

      setSelectedOrder(data);
      setFindings(data.report?.findings || "");
      setImpression(data.report?.impression || "");
      setRecommendations(data.report?.recommendations || "");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load radiology order",
      );
    }
  };

  const createOrder = async (event: SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError("");
    setMessage("");

    if (!patientId.trim() || !encounterId.trim()) {
      setError("Patient ID and encounter ID are required");
      return;
    }

    if (bodyPart.trim().length < 2 || clinicalIndication.trim().length < 3) {
      setError("Enter a valid body part and clinical indication");
      return;
    }

    setSaving(true);

    try {
      const response = await request("/radiology-orders/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          patient_id: patientId.trim(),
          encounter_id: encounterId.trim(),
          imaging_type: imagingType,
          body_part: bodyPart.trim(),
          clinical_indication: clinicalIndication.trim(),
          priority,
          contrast_required: contrastRequired,
          special_instructions: specialInstructions.trim() || null,
        }),
      });

      const data = await readResponse(response);

      setMessage("Radiology order created successfully");
      setPatientId("");
      setEncounterId("");
      setImagingType("X-ray");
      setBodyPart("");
      setClinicalIndication("");
      setPriority("routine");
      setContrastRequired(false);
      setSpecialInstructions("");
      setSelectedOrder(data);

      await loadOrders();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to create radiology order",
      );
    } finally {
      setSaving(false);
    }
  };

  const performAction = async (
    orderId: string,
    action: "start" | "complete" | "approve",
  ) => {
    setError("");
    setMessage("");
    setSaving(true);

    try {
      const response = await request(`/radiology-orders/${orderId}/${action}`, {
        method: "PATCH",
      });

      const data = await readResponse(response);

      setSelectedOrder(data);
      setMessage(
        action === "start"
          ? "Imaging processing started"
          : action === "complete"
            ? "Imaging marked as completed"
            : "Radiology report approved",
      );

      await loadOrders();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed");
    } finally {
      setSaving(false);
    }
  };

  const submitReport = async (event: SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();

    if (!selectedOrder) return;

    if (findings.trim().length < 3 || impression.trim().length < 3) {
      setError("Findings and impression must contain at least 3 characters");
      return;
    }

    setError("");
    setMessage("");
    setSaving(true);

    try {
      const response = await request(
        `/radiology-orders/${selectedOrder.id}/report`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            findings: findings.trim(),
            impression: impression.trim(),
            recommendations: recommendations.trim() || null,
          }),
        },
      );

      const data = await readResponse(response);

      setSelectedOrder(data);
      setMessage("Radiology report submitted successfully");
      await loadOrders();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit report");
    } finally {
      setSaving(false);
    }
  };

  if (!isDoctor && !isTechnician && !isRadiologist) {
    return (
      <div className="rounded-lg border bg-white p-6">
        You do not have permission to access radiology orders.
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">
          Radiology Management
        </h1>
        <p className="mt-1 text-sm text-gray-500">
          Manage imaging requests, examinations, and radiology reports.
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
          <h2 className="mb-5 text-lg font-semibold">Create Imaging Request</h2>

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
                  Imaging Type
                </label>
                <select
                  value={imagingType}
                  onChange={(event) => setImagingType(event.target.value)}
                  className="w-full rounded-lg border px-3 py-2"
                >
                  <option value="X-ray">X-ray</option>
                  <option value="CT">CT</option>
                  <option value="MRI">MRI</option>
                  <option value="Ultrasound">Ultrasound</option>
                  <option value="Mammography">Mammography</option>
                  <option value="Other">Other</option>
                </select>
              </div>

              <div>
                <label className="mb-1 block text-sm font-medium">
                  Body Part
                </label>
                <input
                  value={bodyPart}
                  onChange={(event) => setBodyPart(event.target.value)}
                  required
                  minLength={2}
                  maxLength={150}
                  className="w-full rounded-lg border px-3 py-2"
                  placeholder="e.g. Chest, Left Knee"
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

              <label className="flex items-center gap-2 pt-6 text-sm">
                <input
                  type="checkbox"
                  checked={contrastRequired}
                  onChange={(event) =>
                    setContrastRequired(event.target.checked)
                  }
                  className="h-4 w-4"
                />
                Contrast required
              </label>
            </div>

            <div>
              <label className="mb-1 block text-sm font-medium">
                Clinical Indication
              </label>
              <textarea
                value={clinicalIndication}
                onChange={(event) => setClinicalIndication(event.target.value)}
                required
                minLength={3}
                maxLength={1000}
                rows={3}
                className="w-full rounded-lg border px-3 py-2"
                placeholder="Reason for requesting imaging"
              />
            </div>

            <div>
              <label className="mb-1 block text-sm font-medium">
                Special Instructions
              </label>
              <textarea
                value={specialInstructions}
                onChange={(event) => setSpecialInstructions(event.target.value)}
                maxLength={1000}
                rows={2}
                className="w-full rounded-lg border px-3 py-2"
                placeholder="Optional instructions"
              />
            </div>

            <button
              type="submit"
              disabled={saving}
              className="rounded-lg bg-blue-600 px-5 py-3 font-medium text-white hover:bg-blue-700 disabled:opacity-50"
            >
              {saving ? "Creating..." : "Create Imaging Request"}
            </button>
          </form>
        </section>
      )}

      <section className="rounded-xl border bg-white p-6 shadow-sm">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-semibold">Radiology Orders</h2>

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
              <option value="scheduled">Scheduled</option>
              <option value="in_progress">In Progress</option>
              <option value="completed">Completed</option>
              <option value="reported">Reported</option>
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
          <p className="text-sm text-gray-500">Loading radiology orders...</p>
        ) : orders.length === 0 ? (
          <p className="text-sm text-gray-500">No radiology orders found.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b text-gray-500">
                  <th className="p-3">Order ID</th>
                  <th className="p-3">Patient ID</th>
                  <th className="p-3">Imaging</th>
                  <th className="p-3">Body Part</th>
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
                    <td className="p-3">{order.imaging_type}</td>
                    <td className="p-3">{order.body_part}</td>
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
              <h2 className="text-lg font-semibold">Imaging Request Details</h2>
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
              <strong>Imaging type:</strong> {selectedOrder.imaging_type}
            </p>
            <p>
              <strong>Body part:</strong> {selectedOrder.body_part}
            </p>
            <p>
              <strong>Priority:</strong> {selectedOrder.priority}
            </p>
            <p>
              <strong>Contrast required:</strong>{" "}
              {selectedOrder.contrast_required ? "Yes" : "No"}
            </p>
            <p className="md:col-span-2">
              <strong>Clinical indication:</strong>{" "}
              {selectedOrder.clinical_indication}
            </p>
            <p className="md:col-span-2">
              <strong>Special instructions:</strong>{" "}
              {selectedOrder.special_instructions || "None"}
            </p>
          </div>

          {isTechnician &&
            ["pending", "scheduled"].includes(selectedOrder.status) && (
              <button
                onClick={() => performAction(selectedOrder.id, "start")}
                disabled={saving}
                className="rounded-lg bg-blue-600 px-5 py-2 text-white disabled:opacity-50"
              >
                Start Imaging
              </button>
            )}

          {isTechnician && selectedOrder.status === "in_progress" && (
            <button
              onClick={() => performAction(selectedOrder.id, "complete")}
              disabled={saving}
              className="rounded-lg bg-green-600 px-5 py-2 text-white disabled:opacity-50"
            >
              Mark Imaging Completed
            </button>
          )}

          {isRadiologist && selectedOrder.status === "completed" && (
            <form
              onSubmit={submitReport}
              className="space-y-4 rounded-lg border p-4"
            >
              <h3 className="font-semibold">Create Radiology Report</h3>

              <div>
                <label className="mb-1 block text-sm font-medium">
                  Findings
                </label>
                <textarea
                  value={findings}
                  onChange={(event) => setFindings(event.target.value)}
                  required
                  minLength={3}
                  maxLength={10000}
                  rows={5}
                  className="w-full rounded-lg border px-3 py-2"
                />
              </div>

              <div>
                <label className="mb-1 block text-sm font-medium">
                  Impression
                </label>
                <textarea
                  value={impression}
                  onChange={(event) => setImpression(event.target.value)}
                  required
                  minLength={3}
                  maxLength={5000}
                  rows={3}
                  className="w-full rounded-lg border px-3 py-2"
                />
              </div>

              <div>
                <label className="mb-1 block text-sm font-medium">
                  Recommendations
                </label>
                <textarea
                  value={recommendations}
                  onChange={(event) => setRecommendations(event.target.value)}
                  maxLength={2000}
                  rows={3}
                  className="w-full rounded-lg border px-3 py-2"
                />
              </div>

              <button
                type="submit"
                disabled={saving}
                className="rounded-lg bg-blue-600 px-5 py-2 text-white disabled:opacity-50"
              >
                {saving ? "Submitting..." : "Submit Report"}
              </button>
            </form>
          )}

          {selectedOrder.report && (
            <div className="space-y-3 rounded-lg border p-4">
              <h3 className="font-semibold">Radiology Report</h3>

              <div>
                <h4 className="text-sm font-semibold">Findings</h4>
                <p className="whitespace-pre-wrap text-sm text-gray-700">
                  {selectedOrder.report.findings}
                </p>
              </div>

              <div>
                <h4 className="text-sm font-semibold">Impression</h4>
                <p className="whitespace-pre-wrap text-sm text-gray-700">
                  {selectedOrder.report.impression}
                </p>
              </div>

              <div>
                <h4 className="text-sm font-semibold">Recommendations</h4>
                <p className="whitespace-pre-wrap text-sm text-gray-700">
                  {selectedOrder.report.recommendations || "None"}
                </p>
              </div>

              <p className="text-xs text-gray-500">
                Created:{" "}
                {new Date(selectedOrder.report.created_at).toLocaleString()}
              </p>

              {selectedOrder.report.approved_at && (
                <p className="text-xs text-green-700">
                  Approved:{" "}
                  {new Date(selectedOrder.report.approved_at).toLocaleString()}
                </p>
              )}
            </div>
          )}

          {isRadiologist && selectedOrder.status === "reported" && (
            <button
              onClick={() => performAction(selectedOrder.id, "approve")}
              disabled={saving}
              className="rounded-lg bg-green-600 px-5 py-2 text-white disabled:opacity-50"
            >
              Approve Radiology Report
            </button>
          )}

          {selectedOrder.status === "approved" && (
            <p className="rounded-lg bg-green-50 p-3 text-sm text-green-700">
              This radiology report has been approved.
            </p>
          )}
        </section>
      )}
    </div>
  );
}
