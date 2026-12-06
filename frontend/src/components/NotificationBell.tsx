import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router";
import { apiRequest } from "../services/api";
import { useAuth } from "../context/AuthContext";

type UnreadCountResponse = {
  unread_count?: number;
};

export default function NotificationBell() {
  const { accessToken, refreshAccessToken } = useAuth();
  const navigate = useNavigate();
  const [unreadCount, setUnreadCount] = useState(0);

  const loadUnreadCount = useCallback(async () => {
    if (!accessToken) {
      return;
    }

    try {
      const response = await apiRequest("/notifications/unread-count", {
        method: "GET",
        accessToken,
        refreshAccessToken,
      });

      if (!response.ok) {
        return;
      }

      const data: UnreadCountResponse = await response.json();

      setUnreadCount(
        typeof data.unread_count === "number" &&
          Number.isFinite(data.unread_count)
          ? Math.max(0, data.unread_count)
          : 0,
      );
    } catch {
      return;
    }
  }, [accessToken, refreshAccessToken]);

  useEffect(() => {
    let active = true;

    const load = () => {
      if (active) {
        void loadUnreadCount();
      }
    };

    queueMicrotask(load);

    const interval = window.setInterval(load, 30000);

    window.addEventListener("notifications-updated", load);

    return () => {
      active = false;
      window.clearInterval(interval);
      window.removeEventListener("notifications-updated", load);
    };
  }, [loadUnreadCount]);

  const displayedUnreadCount = accessToken ? unreadCount : 0;

  return (
    <button
      type="button"
      onClick={() => navigate("/notifications")}
      className="relative rounded-lg border border-gray-200 bg-white px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50"
      aria-label={`Notifications, ${displayedUnreadCount} unread`}
    >
      Notifications
      {displayedUnreadCount > 0 && (
        <span className="absolute -right-2 -top-2 flex h-5 min-w-5 items-center justify-center rounded-full bg-red-600 px-1 text-xs font-bold text-white">
          {displayedUnreadCount > 99 ? "99+" : displayedUnreadCount}
        </span>
      )}
    </button>
  );
}
