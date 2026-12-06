import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { useApi } from "../hooks/useApi";
import { useAuth } from "../context/AuthContext";

type StaffRole =
  | "doctor"
  | "nurse"
  | "receptionist"
  | "lab_technician"
  | "pharmacist"
  | "accountant";

type StaffMember = {
  id: string;
  full_name: string;
  email: string;
  phone_number?: string;
  role: StaffRole;
  account_status: string;
  created_at?: string;
};

type StaffResponse = {
  staff: StaffMember[];
  total: number;
};

const staffRoles: { value: StaffRole; label: string }[] = [
  { value: "doctor", label: "Doctor" },
  { value: "nurse", label: "Nurse" },
  { value: "receptionist", label: "Receptionist" },
  { value: "lab_technician", label: "Lab Technician" },
  { value: "pharmacist", label: "Pharmacist" },
  { value: "accountant", label: "Accountant" },
];

export default function StaffManagement() {
  const { request } = useApi();
  const { user } = useAuth();

  const hospitalId = (user as { hospital_id?: string } | null)?.hospital_id;

  const [staff, setStaff] = useState<StaffMember[]>([]);
  const [userId, setUserId] = useState("");
  const [role, setRole] = useState<StaffRole>("doctor");
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [loading, setLoading] = useState(false);
  const [assigning, setAssigning] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const loadStaff = useCallback(async () => {
    if (!hospitalId) return;

    setLoading(true);
    setError("");

    try {
      const response = await request(`/hospitals/${hospitalId}/staff`);
      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Unable to load hospital staff.");
      }

      const result = data as StaffResponse;
      setStaff(result.staff || []);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load hospital staff.",
      );
    } finally {
      setLoading(false);
    }
  }, [hospitalId, request]);

  useEffect(() => {
    void loadStaff();
  }, [loadStaff]);

  const assignStaff = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    if (!hospitalId) {
      setError("Your account is not assigned to a hospital.");
      return;
    }

    if (!userId.trim()) {
      setError("Enter a valid user ID.");
      return;
    }

    setAssigning(true);
    setError("");
    setMessage("");

    try {
      const response = await request(`/hospitals/${hospitalId}/staff`, {
        method: "POST",
        body: JSON.stringify({
          user_id: userId.trim(),
          role,
        }),
      });

      const data = await response.json().catch(() => ({}));

      if (!response.ok) {
        throw new Error(data.detail || "Unable to assign staff member.");
      }

      setMessage(data.message || "Staff member assigned successfully.");
      setUserId("");
      setRole("doctor");

      await loadStaff();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to assign staff member.",
      );
    } finally {
      setAssigning(false);
    }
  };

  const filteredStaff = useMemo(() => {
    const query = search.trim().toLowerCase();

    return staff.filter((member) => {
      const matchesSearch =
        !query ||
        member.full_name.toLowerCase().includes(query) ||
        member.email.toLowerCase().includes(query) ||
        member.phone_number?.toLowerCase().includes(query);

      const matchesRole = roleFilter === "all" || member.role === roleFilter;

      const matchesStatus =
        statusFilter === "all" || member.account_status === statusFilter;

      return matchesSearch && matchesRole && matchesStatus;
    });
  }, [staff, search, roleFilter, statusFilter]);

  const activeCount = staff.filter(
    (member) => member.account_status === "active",
  ).length;

  const inactiveCount = staff.filter(
    (member) => member.account_status === "inactive",
  ).length;

  const inputClass =
    "w-full rounded-lg border border-gray-300 px-3 py-2.5 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100";

  if (user?.role !== "hospital_admin") {
    return (
      <div className="rounded-xl border border-red-200 bg-red-50 p-5 text-sm text-red-700">
        You do not have permission to manage hospital staff.
      </div>
    );
  }

  if (!hospitalId) {
    return (
      <div className="rounded-xl border border-amber-200 bg-amber-50 p-5 text-sm text-amber-800">
        Your account is not assigned to a hospital.
      </div>
    );
  }

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-bold text-gray-900">Staff Management</h2>
          <p className="mt-1 text-sm text-gray-500">
            View and manage staff assigned to your hospital.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void loadStaff()}
          disabled={loading}
          className="rounded-lg border border-gray-300 px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50"
        >
          {loading ? "Refreshing..." : "Refresh Staff"}
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {message && (
        <div className="rounded-lg border border-green-200 bg-green-50 p-3 text-sm text-green-700">
          {message}
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-gray-200 bg-white p-5">
          <p className="text-sm text-gray-500">Total Staff</p>
          <p className="mt-2 text-3xl font-bold text-gray-900">
            {staff.length}
          </p>
        </div>

        <div className="rounded-xl border border-gray-200 bg-white p-5">
          <p className="text-sm text-gray-500">Active Staff</p>
          <p className="mt-2 text-3xl font-bold text-green-600">
            {activeCount}
          </p>
        </div>

        <div className="rounded-xl border border-gray-200 bg-white p-5">
          <p className="text-sm text-gray-500">Inactive Staff</p>
          <p className="mt-2 text-3xl font-bold text-gray-600">
            {inactiveCount}
          </p>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <form
          onSubmit={assignStaff}
          className="space-y-5 rounded-xl border border-gray-200 bg-white p-6"
        >
          <div>
            <h3 className="text-lg font-semibold text-gray-900">
              Assign Staff Member
            </h3>
            <p className="mt-1 text-sm text-gray-500">
              Enter the ID of an eligible existing user.
            </p>
          </div>

          <label className="block space-y-1 text-sm font-medium text-gray-700">
            User ID
            <input
              required
              value={userId}
              onChange={(event) => setUserId(event.target.value)}
              className={inputClass}
              placeholder="Enter user ObjectId"
            />
          </label>

          <label className="block space-y-1 text-sm font-medium text-gray-700">
            Staff Role
            <select
              value={role}
              onChange={(event) => setRole(event.target.value as StaffRole)}
              className={inputClass}
            >
              {staffRoles.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </label>

          <button
            type="submit"
            disabled={assigning}
            className="w-full rounded-lg bg-blue-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {assigning ? "Assigning..." : "Assign Staff"}
          </button>
        </form>

        <div className="space-y-4 rounded-xl border border-gray-200 bg-white p-6">
          <h3 className="text-lg font-semibold text-gray-900">
            Assignment Requirements
          </h3>

          <ul className="space-y-3 text-sm leading-6 text-gray-600">
            <li>1. The target user must already exist.</li>
            <li>2. The user must currently have the patient role.</li>
            <li>3. The account must be active and email verified.</li>
            <li>4. The user must not already belong to another hospital.</li>
            <li>5. The backend verifies hospital administrator permissions.</li>
          </ul>

          <div className="rounded-lg bg-blue-50 p-4 text-sm text-blue-800">
            Assignment changes an eligible user's existing role. It does not
            create a new account.
          </div>
        </div>
      </div>

      <div className="space-y-4 rounded-xl border border-gray-200 bg-white p-6">
        <div>
          <h3 className="text-lg font-semibold text-gray-900">
            Hospital Staff Directory
          </h3>
          <p className="mt-1 text-sm text-gray-500">
            {staff.length} staff member{staff.length === 1 ? "" : "s"} assigned
            to your hospital.
          </p>
        </div>

        <div className="grid gap-3 md:grid-cols-3">
          <input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search name, email or phone..."
            className={inputClass}
          />

          <select
            value={roleFilter}
            onChange={(event) => setRoleFilter(event.target.value)}
            className={inputClass}
          >
            <option value="all">All Roles</option>
            {staffRoles.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </select>

          <select
            value={statusFilter}
            onChange={(event) => setStatusFilter(event.target.value)}
            className={inputClass}
          >
            <option value="all">All Account Statuses</option>
            <option value="active">Active</option>
            <option value="inactive">Inactive</option>
            <option value="suspended">Suspended</option>
          </select>
        </div>

        {loading && staff.length === 0 ? (
          <p className="py-8 text-center text-sm text-gray-500">
            Loading hospital staff...
          </p>
        ) : filteredStaff.length === 0 ? (
          <div className="rounded-lg bg-gray-50 p-8 text-center">
            <p className="font-medium text-gray-700">
              {staff.length === 0
                ? "No staff members assigned yet."
                : "No staff members match your filters."}
            </p>
            <p className="mt-1 text-sm text-gray-500">
              Assigned staff members will appear here.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[750px] text-left text-sm">
              <thead>
                <tr className="border-b border-gray-200 text-xs uppercase text-gray-500">
                  <th className="px-4 py-3">Staff Member</th>
                  <th className="px-4 py-3">Role</th>
                  <th className="px-4 py-3">Phone</th>
                  <th className="px-4 py-3">Account Status</th>
                </tr>
              </thead>

              <tbody>
                {filteredStaff.map((member) => (
                  <tr
                    key={member.id}
                    className="border-b border-gray-100 last:border-0 hover:bg-gray-50"
                  >
                    <td className="px-4 py-4">
                      <p className="font-medium text-gray-900">
                        {member.full_name}
                      </p>
                      <p className="mt-1 text-xs text-gray-500">
                        {member.email}
                      </p>
                    </td>

                    <td className="px-4 py-4 capitalize">
                      {staffRoles.find((item) => item.value === member.role)
                        ?.label || member.role.replaceAll("_", " ")}
                    </td>

                    <td className="px-4 py-4 text-gray-600">
                      {member.phone_number || "—"}
                    </td>

                    <td className="px-4 py-4">
                      <span
                        className={`rounded-full px-2.5 py-1 text-xs font-medium ${
                          member.account_status === "active"
                            ? "bg-green-100 text-green-700"
                            : member.account_status === "suspended"
                              ? "bg-red-100 text-red-700"
                              : "bg-gray-100 text-gray-700"
                        }`}
                      >
                        {member.account_status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <p className="text-xs text-gray-400">
          Showing {filteredStaff.length} of {staff.length} staff members.
        </p>
      </div>

      <div className="rounded-xl border border-gray-200 bg-white p-6">
        <h3 className="font-semibold text-gray-900">Available Staff Roles</h3>

        <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {staffRoles.map((item) => (
            <div
              key={item.value}
              className="rounded-lg border border-gray-200 p-4"
            >
              <p className="font-medium text-gray-900">{item.label}</p>
              <p className="mt-1 text-xs text-gray-500">{item.value}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
