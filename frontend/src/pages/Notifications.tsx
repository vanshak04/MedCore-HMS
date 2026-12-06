import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../services/api";

type NotificationItem = {
  id: string;
  type: string;
  title: string;
  message: string;
  data: Record<string, unknown>;
  is_read: boolean;
  read_at: string | null;
  created_at: string;
};

type Pagination = {
  page: number;
  limit: number;
  total: number;
  total_pages: number;
};

export default function Notifications() {
  const { accessToken, refreshAccessToken } = useAuth();

  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [pagination, setPagination] = useState<Pagination>({
    page: 1,
    limit: 20,
    total: 0,
    total_pages: 0,
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [actionLoading, setActionLoading] = useState(false);

  const loadNotifications = useCallback(
    async (page = 1) => {
      if (!accessToken) return;

      setLoading(true);
      setError("");

      try {
        const response = await apiRequest(
          `/notifications/me?page=${page}&limit=20`,
          {
            method: "GET",
            accessToken,
            refreshAccessToken,
          },
        );

        const data = await response.json();

        if (!response.ok) {
          throw new Error(data.detail || "Unable to load notifications");
        }

        setNotifications(data.notifications ?? []);
        setPagination(
          data.pagination ?? {
            page,
            limit: 20,
            total: 0,
            total_pages: 0,
          },
        );
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Unable to load notifications",
        );
      } finally {
        setLoading(false);
      }
    },
    [accessToken, refreshAccessToken],
  );

  useEffect(() => {
    let active = true;
    queueMicrotask(() => {
      if (active) void loadNotifications(1);
    });
    return () => {
      active = false;
    };
  }, [loadNotifications]);

  const markAsRead = async (notificationId: string) => {
    if (!accessToken) return;

    setActionLoading(true);
    setError("");

    try {
      const response = await apiRequest(
        `/notifications/${notificationId}/read`,
        {
          method: "PATCH",
          accessToken,
          refreshAccessToken,
        },
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Unable to update notification");
      }

      setNotifications((current) =>
        current.map((notification) =>
          notification.id === notificationId
            ? { ...notification, is_read: true }
            : notification,
        ),
      );
      window.dispatchEvent(new Event("notifications-updated"));
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to update notification",
      );
    } finally {
      setActionLoading(false);
    }
  };

  const markAllAsRead = async () => {
    if (!accessToken) return;

    setActionLoading(true);
    setError("");

    try {
      const response = await apiRequest("/notifications/read-all", {
        method: "PATCH",
        accessToken,
        refreshAccessToken,
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Unable to update notifications");
      }

      setNotifications((current) =>
        current.map((notification) => ({
          ...notification,
          is_read: true,
        })),
      );
      window.dispatchEvent(new Event("notifications-updated"));
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to update notifications",
      );
    } finally {
      setActionLoading(false);
    }
  };

  const unreadCount = notifications.filter(
    (notification) => !notification.is_read,
  ).length;

  const formatDate = (value: string) => {
    const date = new Date(value);

    if (Number.isNaN(date.getTime())) return "Date unavailable";

    return date.toLocaleString();
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Notifications</h1>
          <p className="mt-1 text-sm text-gray-500">
            {unreadCount} unread on this page
          </p>
        </div>

        <button
          type="button"
          onClick={markAllAsRead}
          disabled={actionLoading || unreadCount === 0}
          className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
        >
          Mark all as read
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          {error}
        </div>
      )}

      {loading ? (
        <div className="rounded-xl border bg-white p-8 text-center text-gray-500">
          Loading notifications...
        </div>
      ) : notifications.length === 0 ? (
        <div className="rounded-xl border bg-white p-10 text-center">
          <h2 className="font-semibold text-gray-800">No notifications</h2>
          <p className="mt-2 text-sm text-gray-500">You're all caught up.</p>
        </div>
      ) : (
        <div className="space-y-3">
          {notifications.map((notification) => (
            <article
              key={notification.id}
              className={`rounded-xl border bg-white p-5 shadow-sm ${
                notification.is_read
                  ? "border-gray-200"
                  : "border-blue-200 bg-blue-50/40"
              }`}
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="font-semibold text-gray-900">
                      {notification.title}
                    </h2>

                    {!notification.is_read && (
                      <span className="rounded-full bg-blue-100 px-2 py-1 text-xs font-medium text-blue-700">
                        Unread
                      </span>
                    )}
                  </div>

                  <p className="mt-2 text-sm leading-6 text-gray-700">
                    {notification.message}
                  </p>

                  <p className="mt-3 text-xs capitalize text-gray-500">
                    {notification.type.replaceAll("_", " ")} ·{" "}
                    {formatDate(notification.created_at)}
                  </p>
                </div>

                {!notification.is_read && (
                  <button
                    type="button"
                    onClick={() => markAsRead(notification.id)}
                    disabled={actionLoading}
                    className="rounded-lg border border-blue-200 px-3 py-2 text-sm font-medium text-blue-700 hover:bg-blue-50 disabled:opacity-50"
                  >
                    Mark as read
                  </button>
                )}
              </div>
            </article>
          ))}
        </div>
      )}

      {!loading && pagination.total_pages > 1 && (
        <div className="flex items-center justify-between gap-3">
          <button
            type="button"
            onClick={() => void loadNotifications(pagination.page - 1)}
            disabled={pagination.page <= 1}
            className="rounded-lg border px-4 py-2 text-sm disabled:opacity-40"
          >
            Previous
          </button>

          <span className="text-sm text-gray-600">
            Page {pagination.page} of {pagination.total_pages}
          </span>

          <button
            type="button"
            onClick={() => void loadNotifications(pagination.page + 1)}
            disabled={pagination.page >= pagination.total_pages}
            className="rounded-lg border px-4 py-2 text-sm disabled:opacity-40"
          >
            Next
          </button>
        </div>
      )}
    </div>
  );
}
