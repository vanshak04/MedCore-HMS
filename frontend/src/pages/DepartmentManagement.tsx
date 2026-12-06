import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { useApi } from "../hooks/useApi";
import { useAuth } from "../context/AuthContext";

type Department = {
  id: string;
  hospital_id: string;
  name: string;
  description?: string | null;
  status: "active" | "inactive";
  created_at: string;
  updated_at: string;
};

type DepartmentForm = {
  name: string;
  description: string;
};

const initialForm: DepartmentForm = {
  name: "",
  description: "",
};

export default function DepartmentManagement() {
  const { request } = useApi();
  const { user } = useAuth();

  const hospitalId = (user as { hospital_id?: string } | null)?.hospital_id;

  const [departments, setDepartments] = useState<Department[]>([]);
  const [form, setForm] = useState<DepartmentForm>(initialForm);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [showForm, setShowForm] = useState(false);
  const [search, setSearch] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const loadDepartments = useCallback(async () => {
    if (!hospitalId) {
      setError("Your account is not assigned to a hospital.");
      setLoading(false);
      return;
    }

    setLoading(true);
    setError("");

    try {
      const response = await request(`/departments/${hospitalId}`);

      const data = await response.json().catch(() => []);

      if (!response.ok) {
        throw new Error(data.detail || "Unable to load departments.");
      }

      const departmentList = Array.isArray(data)
        ? data
        : (data.departments ?? []);

      setDepartments(
        departmentList.map((department: Department & { _id?: string }) => ({
          ...department,
          id: department.id ?? department._id ?? "",
        })),
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load departments.",
      );
    } finally {
      setLoading(false);
    }
  }, [hospitalId, request]);

  useEffect(() => {
    let active = true;
    queueMicrotask(() => {
      if (active) void loadDepartments();
    });
    return () => {
      active = false;
    };
  }, [loadDepartments]);

  const resetForm = () => {
    setForm(initialForm);
    setEditingId(null);
    setShowForm(false);
  };

  const submitDepartment = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    if (!hospitalId) {
      setError("Hospital assignment is missing.");
      return;
    }

    setSaving(true);
    setError("");
    setMessage("");

    const payload = {
      name: form.name.trim(),
      description: form.description.trim() || null,
    };

    try {
      const endpoint = editingId
        ? `/departments/${hospitalId}/${editingId}`
        : `/departments/${hospitalId}`;

      const response = await request(endpoint, {
        method: editingId ? "PATCH" : "POST",
        body: JSON.stringify(payload),
      });

      const data = await response.json().catch(() => ({}));

      if (!response.ok) {
        throw new Error(data.detail || "Unable to save department.");
      }

      setMessage(
        editingId
          ? "Department updated successfully."
          : "Department created successfully.",
      );

      resetForm();
      await loadDepartments();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to save department.",
      );
    } finally {
      setSaving(false);
    }
  };

  const editDepartment = (department: Department) => {
    setForm({
      name: department.name,
      description: department.description ?? "",
    });

    setEditingId(department.id);
    setShowForm(true);
  };

  const deactivateDepartment = async (department: Department) => {
    if (!hospitalId) return;

    if (
      !window.confirm(`Are you sure you want to deactivate ${department.name}?`)
    ) {
      return;
    }

    setError("");
    setMessage("");

    try {
      const response = await request(
        `/departments/${hospitalId}/${department.id}/deactivate`,
        { method: "PATCH" },
      );

      const data = await response.json().catch(() => ({}));

      if (!response.ok) {
        throw new Error(data.detail || "Unable to deactivate department.");
      }

      setMessage("Department deactivated successfully.");
      await loadDepartments();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to deactivate department.",
      );
    }
  };

  const filteredDepartments = departments.filter((department) =>
    department.name.toLowerCase().includes(search.toLowerCase()),
  );

  const inputClass =
    "w-full rounded-lg border border-gray-300 px-3 py-2.5 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100";

  if (!hospitalId) {
    return (
      <div className="rounded-xl border border-amber-200 bg-amber-50 p-5 text-sm text-amber-800">
        Your account is not assigned to a hospital. Department management
        requires a hospital assignment.
      </div>
    );
  }

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-gray-900">
            Department Management
          </h2>
          <p className="mt-1 text-sm text-gray-500">
            Create and manage your hospital departments.
          </p>
        </div>

        <button
          onClick={() => {
            resetForm();
            setShowForm(true);
          }}
          className="rounded-lg bg-blue-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-blue-700"
        >
          Add Department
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

      {showForm && (
        <form
          onSubmit={submitDepartment}
          className="space-y-5 rounded-xl border border-gray-200 bg-white p-6"
        >
          <h3 className="text-lg font-semibold text-gray-900">
            {editingId ? "Edit Department" : "Create Department"}
          </h3>

          <div className="space-y-4">
            <label className="block space-y-1 text-sm font-medium text-gray-700">
              Department name
              <input
                required
                minLength={2}
                maxLength={100}
                className={inputClass}
                placeholder="e.g. Cardiology"
                value={form.name}
                onChange={(event) =>
                  setForm((previous) => ({
                    ...previous,
                    name: event.target.value,
                  }))
                }
              />
            </label>

            <label className="block space-y-1 text-sm font-medium text-gray-700">
              Description
              <textarea
                maxLength={500}
                rows={3}
                className={inputClass}
                placeholder="Describe the department..."
                value={form.description}
                onChange={(event) =>
                  setForm((previous) => ({
                    ...previous,
                    description: event.target.value,
                  }))
                }
              />
            </label>
          </div>

          <div className="flex flex-wrap gap-3">
            <button
              type="submit"
              disabled={saving}
              className="rounded-lg bg-blue-600 px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
            >
              {saving
                ? "Saving..."
                : editingId
                  ? "Update Department"
                  : "Create Department"}
            </button>

            <button
              type="button"
              onClick={resetForm}
              className="rounded-lg border border-gray-300 px-5 py-2.5 text-sm font-medium text-gray-700"
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <div className="rounded-xl border border-gray-200 bg-white p-5">
          <p className="text-sm text-gray-500">Total departments</p>
          <p className="mt-2 text-3xl font-bold text-gray-900">
            {departments.length}
          </p>
        </div>

        <div className="rounded-xl border border-gray-200 bg-white p-5">
          <p className="text-sm text-gray-500">Active departments</p>
          <p className="mt-2 text-3xl font-bold text-green-600">
            {departments.filter((item) => item.status === "active").length}
          </p>
        </div>

        <div className="rounded-xl border border-gray-200 bg-white p-5">
          <p className="text-sm text-gray-500">Inactive departments</p>
          <p className="mt-2 text-3xl font-bold text-gray-500">
            {departments.filter((item) => item.status === "inactive").length}
          </p>
        </div>
      </div>

      <div className="rounded-xl border border-gray-200 bg-white p-4">
        <input
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          placeholder="Search departments..."
          className={inputClass}
        />
      </div>

      <div className="overflow-hidden rounded-xl border border-gray-200 bg-white">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-gray-50 text-gray-600">
              <tr>
                <th className="px-5 py-4">Department</th>
                <th className="px-5 py-4">Description</th>
                <th className="px-5 py-4">Status</th>
                <th className="px-5 py-4">Actions</th>
              </tr>
            </thead>

            <tbody className="divide-y divide-gray-100">
              {loading ? (
                <tr>
                  <td
                    colSpan={4}
                    className="px-5 py-10 text-center text-gray-500"
                  >
                    Loading departments...
                  </td>
                </tr>
              ) : filteredDepartments.length === 0 ? (
                <tr>
                  <td
                    colSpan={4}
                    className="px-5 py-10 text-center text-gray-500"
                  >
                    No departments found.
                  </td>
                </tr>
              ) : (
                filteredDepartments.map((department) => (
                  <tr key={department.id} className="hover:bg-gray-50">
                    <td className="px-5 py-4 font-medium text-gray-900">
                      {department.name}
                    </td>

                    <td className="max-w-sm px-5 py-4 text-gray-600">
                      {department.description || "—"}
                    </td>

                    <td className="px-5 py-4">
                      <span
                        className={`rounded-full px-3 py-1 text-xs font-medium ${
                          department.status === "active"
                            ? "bg-green-100 text-green-700"
                            : "bg-gray-100 text-gray-600"
                        }`}
                      >
                        {department.status}
                      </span>
                    </td>

                    <td className="px-5 py-4">
                      <div className="flex flex-wrap gap-3">
                        <button
                          onClick={() => editDepartment(department)}
                          className="font-medium text-blue-600 hover:underline"
                        >
                          Edit
                        </button>

                        {department.status === "active" && (
                          <button
                            onClick={() =>
                              void deactivateDepartment(department)
                            }
                            className="font-medium text-red-600 hover:underline"
                          >
                            Deactivate
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
