import { useCallback, useEffect, useState } from "react";
import { useApi } from "../hooks/useApi";

type Appointment = {
  _id: string;
  doctor_id: string;
  department_id: string;
  scheduled_at: string;
  ends_at: string;
  duration_minutes: number;
  reason: string;
  status: string;
  appointment_type: string;
  doctor_name: string;
  department_name: string;
};

type AppointmentResponse = {
  appointments: Appointment[];
  total: number;
  page: number;
  total_pages: number;
};

type ApiResponse = {
  detail?: string;
  message?: string;
};

const statuses = [
  "ALL",
  "PENDING",
  "CONFIRMED",
  "IN_PROGRESS",
  "COMPLETED",
  "CANCELLED",
  "NO_SHOW",
];

async function readResponse(response: Response): Promise<ApiResponse> {
  try {
    return await response.json();
  } catch {
    return {};
  }
}

function getLocalDateTimeValue(dateValue: string): string {
  const date = new Date(dateValue);

  if (Number.isNaN(date.getTime())) {
    return "";
  }

  const localDate = new Date(date.getTime() - date.getTimezoneOffset() * 60000);

  return localDate.toISOString().slice(0, 16);
}

function getCurrentLocalDateTime(): string {
  return getLocalDateTimeValue(new Date().toISOString());
}

export default function AppointmentList() {
  const { request } = useApi();

  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [status, setStatus] = useState("ALL");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [actionId, setActionId] = useState("");
  const [editingAppointmentId, setEditingAppointmentId] = useState("");
  const [selectedDate, setSelectedDate] = useState("");
  const [minimumDateTime] = useState(getCurrentLocalDateTime);
  const loadAppointments = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      const params = new URLSearchParams({
        page: String(page),
        limit: "10",
      });

      if (status !== "ALL") {
        params.set("appointment_status", status);
      }

      const response = await request(
        `/appointments/my-appointments?${params.toString()}`,
      );

      const data = await readResponse(response);

      if (!response.ok) {
        throw new Error(data.detail || "Unable to load appointments.");
      }

      const appointmentData = data as AppointmentResponse;

      setAppointments(appointmentData.appointments || []);
      setTotalPages(Math.max(appointmentData.total_pages || 1, 1));
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load appointments.",
      );
    } finally {
      setLoading(false);
    }
  }, [request, page, status]);

  useEffect(() => {
    let active = true;

    const load = async () => {
      await Promise.resolve();

      if (active) {
        await loadAppointments();
      }
    };

    void load();

    return () => {
      active = false;
    };
  }, [loadAppointments]);

  const cancelAppointment = async (appointmentId: string) => {
    if (!window.confirm("Are you sure you want to cancel this appointment?")) {
      return;
    }

    setActionId(appointmentId);
    setError("");
    setMessage("");

    try {
      const response = await request(
        `/appointments/my-appointments/${appointmentId}/cancel`,
        { method: "PATCH" },
      );

      const data = await readResponse(response);

      if (!response.ok) {
        throw new Error(data.detail || "Unable to cancel appointment.");
      }

      setMessage(data.message || "Appointment cancelled successfully.");
      window.dispatchEvent(new Event("notifications-updated"));
      await loadAppointments();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Cancellation failed.");
    } finally {
      setActionId("");
    }
  };

  const openRescheduleEditor = (appointment: Appointment) => {
    setError("");
    setMessage("");
    setEditingAppointmentId(appointment._id);
    setSelectedDate(getLocalDateTimeValue(appointment.scheduled_at));
  };

  const closeRescheduleEditor = () => {
    setEditingAppointmentId("");
    setSelectedDate("");
  };

  const rescheduleAppointment = async (appointmentId: string) => {
    if (!selectedDate) {
      setError("Please select a new date and time.");
      return;
    }

    const newDate = new Date(selectedDate);

    if (
      Number.isNaN(newDate.getTime()) ||
      newDate.getTime() <= new Date().getTime()
    ) {
      setError("Please select a valid future date and time.");
      return;
    }

    setActionId(appointmentId);
    setError("");
    setMessage("");

    try {
      const response = await request(
        `/appointments/my-appointments/${appointmentId}/reschedule`,
        {
          method: "PATCH",
          body: JSON.stringify({
            scheduled_at: newDate.toISOString(),
          }),
        },
      );

      const data = await readResponse(response);

      if (!response.ok) {
        if (response.status === 409) {
          throw new Error(
            data.detail ||
              "This appointment slot is no longer available. Please choose another time.",
          );
        }

        throw new Error(data.detail || "Unable to reschedule appointment.");
      }

      setMessage(data.message || "Appointment rescheduled successfully.");
      closeRescheduleEditor();
      window.dispatchEvent(new Event("notifications-updated"));
      await loadAppointments();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Rescheduling failed.");
    } finally {
      setActionId("");
    }
  };

  return (
    <section className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-gray-900">My Appointments</h2>
          <p className="mt-1 text-sm text-gray-500">
            View and manage your appointments.
          </p>
        </div>

        <select
          value={status}
          onChange={(event) => {
            setStatus(event.target.value);
            setPage(1);
            setMessage("");
          }}
          className="rounded-lg border border-gray-300 bg-white px-3 py-2"
        >
          {statuses.map((item) => (
            <option key={item} value={item}>
              {item === "ALL" ? "All statuses" : item.replaceAll("_", " ")}
            </option>
          ))}
        </select>
      </div>

      {error && (
        <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p>
      )}

      {message && (
        <p className="rounded-lg bg-green-50 p-3 text-sm text-green-700">
          {message}
        </p>
      )}

      {loading ? (
        <p className="rounded-xl bg-white p-6 text-center text-gray-500">
          Loading appointments...
        </p>
      ) : appointments.length === 0 ? (
        <p className="rounded-xl border bg-white p-8 text-center text-gray-500">
          No appointments found.
        </p>
      ) : (
        <div className="space-y-4">
          {appointments.map((appointment) => {
            const canManage = ["PENDING", "CONFIRMED"].includes(
              appointment.status,
            );

            const isEditing = editingAppointmentId === appointment._id;

            const isWorking = actionId === appointment._id;

            return (
              <article
                key={appointment._id}
                className="rounded-xl border bg-white p-5 shadow-sm"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <p className="font-semibold text-gray-900">Appointment</p>
                    <p className="mt-1 text-sm text-gray-500">
                      Dr.{" "}
                      {appointment.doctor_name ||
                        "Doctor information unavailable"}
                    </p>
                  </div>

                  <span className="rounded-full bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-700">
                    {appointment.status.replaceAll("_", " ")}
                  </span>
                </div>

                <div className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
                  <div>
                    <p className="text-gray-500">Date and time</p>
                    <p className="mt-1 font-medium text-gray-900">
                      {new Date(appointment.scheduled_at).toLocaleString()}
                    </p>
                  </div>

                  <div>
                    <p className="text-gray-500">Duration</p>
                    <p className="mt-1 font-medium text-gray-900">
                      {appointment.duration_minutes} minutes
                    </p>
                  </div>

                  <div>
                    <p className="text-gray-500">Department</p>
                    <p className="mt-1 font-medium text-gray-900">
                      {appointment.department_name ||
                        "Department information unavailable"}
                    </p>
                  </div>

                  <div>
                    <p className="text-gray-500">Type</p>
                    <p className="mt-1 font-medium text-gray-900">
                      {appointment.appointment_type}
                    </p>
                  </div>
                </div>

                <div className="mt-4">
                  <p className="text-sm text-gray-500">Reason</p>
                  <p className="mt-1 text-sm text-gray-900">
                    {appointment.reason}
                  </p>
                </div>

                {canManage && (
                  <div className="mt-5 border-t pt-4">
                    {isEditing ? (
                      <div className="space-y-3">
                        <label
                          htmlFor={`reschedule-${appointment._id}`}
                          className="block text-sm font-medium text-gray-700"
                        >
                          Select new date and time
                        </label>

                        <input
                          id={`reschedule-${appointment._id}`}
                          type="datetime-local"
                          value={selectedDate}
                          min={minimumDateTime}
                          onChange={(event) =>
                            setSelectedDate(event.target.value)
                          }
                          disabled={isWorking}
                          className="w-full rounded-lg border border-gray-300 px-3 py-2 sm:max-w-sm"
                        />

                        <div className="flex flex-wrap gap-3">
                          <button
                            onClick={() =>
                              rescheduleAppointment(appointment._id)
                            }
                            disabled={isWorking || !selectedDate}
                            className="rounded-lg bg-blue-600 px-4 py-2 text-sm text-white hover:bg-blue-700 disabled:opacity-50"
                          >
                            {isWorking ? "Saving..." : "Save Changes"}
                          </button>

                          <button
                            onClick={closeRescheduleEditor}
                            disabled={isWorking}
                            className="rounded-lg border px-4 py-2 text-sm text-gray-700 hover:bg-gray-50 disabled:opacity-50"
                          >
                            Cancel
                          </button>
                        </div>
                      </div>
                    ) : (
                      <div className="flex flex-wrap gap-3">
                        <button
                          onClick={() => openRescheduleEditor(appointment)}
                          disabled={isWorking || Boolean(editingAppointmentId)}
                          className="rounded-lg bg-blue-600 px-4 py-2 text-sm text-white hover:bg-blue-700 disabled:opacity-50"
                        >
                          Reschedule
                        </button>

                        <button
                          onClick={() => cancelAppointment(appointment._id)}
                          disabled={isWorking || Boolean(editingAppointmentId)}
                          className="rounded-lg bg-red-600 px-4 py-2 text-sm text-white hover:bg-red-700 disabled:opacity-50"
                        >
                          {isWorking ? "Processing..." : "Cancel Appointment"}
                        </button>
                      </div>
                    )}
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}

      <div className="flex items-center justify-between">
        <button
          disabled={page <= 1 || loading}
          onClick={() => setPage((current) => current - 1)}
          className="rounded-lg border px-4 py-2 text-sm disabled:opacity-40"
        >
          Previous
        </button>

        <span className="text-sm text-gray-500">
          Page {page} of {totalPages}
        </span>

        <button
          disabled={page >= totalPages || loading}
          onClick={() => setPage((current) => current + 1)}
          className="rounded-lg border px-4 py-2 text-sm disabled:opacity-40"
        >
          Next
        </button>
      </div>
    </section>
  );
}
