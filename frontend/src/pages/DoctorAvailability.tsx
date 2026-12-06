import { useCallback, useEffect, useState } from "react";
import { useApi } from "../hooks/useApi";
import { useAuth } from "../context/AuthContext";

type Period = {
  start_time: string;
  end_time: string;
};

type ScheduleDay = {
  weekday: number;
  periods: Period[];
};

type AvailabilityResponse = {
  weekly_schedule?: ScheduleDay[];
  timezone?: string;
  slot_duration_minutes?: number;
  detail?: string;
};

const weekdays = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];

const createDefaultSchedule = (): ScheduleDay[] =>
  weekdays.map((_, weekday) => ({
    weekday,
    periods: [],
  }));

async function readResponse(response: Response) {
  try {
    return await response.json();
  } catch {
    return {};
  }
}

export default function DoctorAvailability() {
  const { request } = useApi();
  const { user } = useAuth();

  const [timezone, setTimezone] = useState("Asia/Kolkata");
  const [slotDuration, setSlotDuration] = useState(30);
  const [schedule, setSchedule] = useState<ScheduleDay[]>(
    createDefaultSchedule(),
  );
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [scheduleExists, setScheduleExists] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const availabilityUrl =
    user?.hospital_id && user?.id
      ? `/doctor-availability/${user.hospital_id}/${user.id}`
      : "";

  const loadAvailability = useCallback(async () => {
    if (!availabilityUrl) {
      setLoading(false);
      return;
    }

    setLoading(true);
    setError("");

    try {
      const response = await request(availabilityUrl);
      const data: AvailabilityResponse = await readResponse(response);

      if (response.status === 404) {
        setScheduleExists(false);
        setSchedule(createDefaultSchedule());
        setTimezone("Asia/Kolkata");
        setSlotDuration(30);
        return;
      }

      if (!response.ok) {
        throw new Error(data.detail || "Unable to load availability.");
      }

      setScheduleExists(true);
      setSchedule(
        data.weekly_schedule?.length
          ? weekdays.map((_, weekday) => {
              const existingDay = data.weekly_schedule?.find(
                (item) => item.weekday === weekday,
              );

              return {
                weekday,
                periods: existingDay?.periods ?? [],
              };
            })
          : createDefaultSchedule(),
      );
      setTimezone(data.timezone || "Asia/Kolkata");
      setSlotDuration(data.slot_duration_minutes || 30);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load availability.",
      );
    } finally {
      setLoading(false);
    }
  }, [availabilityUrl, request]);

  useEffect(() => {
    let active = true;
    queueMicrotask(() => {
      if (!active) return;
      if (user?.role === "doctor") {
        void loadAvailability();
      } else {
        setLoading(false);
      }
    });
    return () => {
      active = false;
    };
  }, [user?.role, loadAvailability]);

  const updateDay = (weekday: number, periods: Period[]) => {
    setSchedule((previous) =>
      previous.map((day) =>
        day.weekday === weekday ? { ...day, periods } : day,
      ),
    );
  };

  const addPeriod = (weekday: number) => {
    const day = schedule.find((item) => item.weekday === weekday);

    updateDay(weekday, [
      ...(day?.periods ?? []),
      { start_time: "09:00", end_time: "17:00" },
    ]);
  };

  const updatePeriod = (
    weekday: number,
    index: number,
    field: keyof Period,
    value: string,
  ) => {
    const day = schedule.find((item) => item.weekday === weekday);

    if (!day) return;

    updateDay(
      weekday,
      day.periods.map((period, periodIndex) =>
        periodIndex === index ? { ...period, [field]: value } : period,
      ),
    );
  };

  const removePeriod = (weekday: number, index: number) => {
    const day = schedule.find((item) => item.weekday === weekday);

    if (!day) return;

    updateDay(
      weekday,
      day.periods.filter((_, periodIndex) => periodIndex !== index),
    );
  };

  const saveAvailability = async () => {
    setMessage("");
    setError("");

    if (!availabilityUrl || !user?.hospital_id || !user.id) {
      setError("Your account is not assigned to a hospital.");
      return;
    }

    try {
      new Intl.DateTimeFormat("en-US", { timeZone: timezone.trim() });
    } catch {
      setError("Please enter a valid IANA timezone.");
      return;
    }

    if (!schedule.some((day) => day.periods.length > 0)) {
      setError("Add at least one working period before saving.");
      return;
    }

    for (const day of schedule) {
      const periods = [...day.periods].sort((a, b) =>
        a.start_time.localeCompare(b.start_time),
      );

      for (let index = 0; index < periods.length; index++) {
        const period = periods[index];

        if (
          !period.start_time ||
          !period.end_time ||
          !/^([01]\d|2[0-3]):[0-5]\d$/.test(period.start_time) ||
          !/^([01]\d|2[0-3]):[0-5]\d$/.test(period.end_time) ||
          period.start_time >= period.end_time
        ) {
          setError(`Invalid working hours on ${weekdays[day.weekday]}.`);
          return;
        }

        if (index > 0 && periods[index - 1].end_time > period.start_time) {
          setError(`Working periods overlap on ${weekdays[day.weekday]}.`);
          return;
        }
      }
    }

    setSaving(true);

    try {
      const payload = {
        timezone: timezone.trim(),
        slot_duration_minutes: slotDuration,
        weekly_schedule: schedule
          .filter((day) => day.periods.length > 0)
          .map((day) => ({
            weekday: day.weekday,
            periods: [...day.periods].sort((a, b) =>
              a.start_time.localeCompare(b.start_time),
            ),
          })),
      };

      const response = await request(availabilityUrl, {
        method: scheduleExists ? "PUT" : "POST",
        body: JSON.stringify(payload),
      });

      const data: AvailabilityResponse = await readResponse(response);

      if (!response.ok) {
        if (response.status === 409 && !scheduleExists) {
          setScheduleExists(true);
          throw new Error(
            "A schedule already exists. Reload the page and try again.",
          );
        }

        throw new Error(data.detail || "Unable to save availability.");
      }

      setScheduleExists(true);
      setMessage("Doctor availability saved successfully.");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to save availability.",
      );
    } finally {
      setSaving(false);
    }
  };

  if (user?.role !== "doctor") {
    return (
      <div className="rounded-xl border bg-white p-6 text-gray-600">
        Doctor availability management is only available to doctors.
      </div>
    );
  }

  if (!user.hospital_id) {
    return (
      <div className="rounded-xl border bg-white p-6 text-amber-700">
        Your account is not assigned to a hospital.
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">
          Doctor Availability
        </h1>
        <p className="mt-1 text-sm text-gray-500">
          Configure and manage your weekly working schedule.
        </p>
      </div>

      {loading ? (
        <div className="rounded-xl border bg-white p-8 text-center text-gray-500">
          Loading your availability...
        </div>
      ) : (
        <>
          <div className="rounded-xl border bg-white p-6 shadow-sm">
            <div className="grid gap-5 sm:grid-cols-2">
              <div>
                <label className="mb-2 block text-sm font-medium text-gray-700">
                  Timezone
                </label>
                <input
                  value={timezone}
                  onChange={(event) => setTimezone(event.target.value)}
                  placeholder="Asia/Kolkata"
                  className="w-full rounded-lg border px-4 py-3 outline-none focus:border-blue-500"
                />
                <p className="mt-1 text-xs text-gray-500">
                  Enter a valid IANA timezone.
                </p>
              </div>

              <div>
                <label className="mb-2 block text-sm font-medium text-gray-700">
                  Appointment Slot Duration
                </label>
                <select
                  value={slotDuration}
                  onChange={(event) =>
                    setSlotDuration(Number(event.target.value))
                  }
                  className="w-full rounded-lg border px-4 py-3"
                >
                  {[10, 15, 20, 30, 45, 60].map((duration) => (
                    <option key={duration} value={duration}>
                      {duration} minutes
                    </option>
                  ))}
                </select>
              </div>
            </div>
          </div>

          {weekdays.map((weekday, index) => {
            const day = schedule.find((item) => item.weekday === index);

            return (
              <div
                key={weekday}
                className="rounded-xl border bg-white p-6 shadow-sm"
              >
                <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                  <h2 className="font-semibold text-gray-900">{weekday}</h2>

                  <button
                    type="button"
                    onClick={() => addPeriod(index)}
                    className="rounded-lg bg-blue-50 px-4 py-2 text-sm font-medium text-blue-700 hover:bg-blue-100"
                  >
                    Add working period
                  </button>
                </div>

                {day?.periods.length === 0 && (
                  <p className="text-sm text-gray-500">Not available</p>
                )}

                <div className="space-y-3">
                  {day?.periods.map((period, periodIndex) => (
                    <div
                      key={periodIndex}
                      className="flex flex-wrap items-end gap-4"
                    >
                      <div className="min-w-0 flex-1">
                        <label className="mb-1 block text-xs text-gray-500">
                          Start time
                        </label>
                        <input
                          type="time"
                          value={period.start_time}
                          onChange={(event) =>
                            updatePeriod(
                              index,
                              periodIndex,
                              "start_time",
                              event.target.value,
                            )
                          }
                          className="w-full rounded-lg border px-3 py-2"
                        />
                      </div>

                      <div className="min-w-0 flex-1">
                        <label className="mb-1 block text-xs text-gray-500">
                          End time
                        </label>
                        <input
                          type="time"
                          value={period.end_time}
                          onChange={(event) =>
                            updatePeriod(
                              index,
                              periodIndex,
                              "end_time",
                              event.target.value,
                            )
                          }
                          className="w-full rounded-lg border px-3 py-2"
                        />
                      </div>

                      <button
                        type="button"
                        onClick={() => removePeriod(index, periodIndex)}
                        className="rounded-lg bg-red-50 px-4 py-2 text-sm text-red-600 hover:bg-red-100"
                      >
                        Remove
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            );
          })}

          {error && (
            <p
              role="alert"
              className="rounded-lg bg-red-50 p-3 text-sm text-red-700"
            >
              {error}
            </p>
          )}

          {message && (
            <p
              role="status"
              className="rounded-lg bg-green-50 p-3 text-sm text-green-700"
            >
              {message}
            </p>
          )}

          <button
            type="button"
            onClick={saveAvailability}
            disabled={saving}
            className="rounded-lg bg-blue-600 px-6 py-3 font-medium text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {saving
              ? "Saving..."
              : scheduleExists
                ? "Update Availability"
                : "Create Availability"}
          </button>
        </>
      )}
    </div>
  );
}
