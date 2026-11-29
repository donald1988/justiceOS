"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CalendarClock,
  CheckCircle2,
  Circle,
  Clock,
  Plus,
  Sparkles,
  Trash2,
  Undo2,
} from "lucide-react";
import { useState } from "react";

import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useI18n, type MessageKey } from "@/lib/i18n";
import { addDays, formatDateTime, fromLocalInput, PRIORITIES, startOfDay } from "@/lib/scheduling";
import type { Matter, Task, TaskPriority, TeamMember } from "@/lib/types";

type Scope = "mine" | "delegated" | "done";
type Group = "overdue" | "today" | "week" | "later" | "none";
const GROUPS: Group[] = ["overdue", "today", "week", "later", "none"];
const PRIORITY_RANK: Record<TaskPriority, number> = { URGENT: 0, HIGH: 1, MEDIUM: 2, LOW: 3 };

function groupOf(task: Task, now: Date): Group {
  if (!task.due_at) return "none";
  const due = new Date(task.due_at);
  if (due < now) return "overdue";
  if (due < addDays(startOfDay(now), 1)) return "today";
  if (due < addDays(startOfDay(now), 8)) return "week";
  return "later";
}

export default function TasksPage() {
  const queryClient = useQueryClient();
  const { t, language } = useI18n();
  const [scope, setScope] = useState<Scope>("mine");
  const [title, setTitle] = useState("");
  const [priority, setPriority] = useState<TaskPriority>("MEDIUM");
  const [dueAt, setDueAt] = useState("");
  const [estimate, setEstimate] = useState(30);
  const [assigneeId, setAssigneeId] = useState("");
  const [matterId, setMatterId] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [planMessage, setPlanMessage] = useState<{ planned: number; atRisk: Task[] } | null>(null);

  const tasksQuery = useQuery({
    queryKey: ["tasks", scope],
    queryFn: () =>
      apiRequest<Task[]>(
        scope === "done"
          ? "/api/v1/scheduling/tasks/?status=done"
          : `/api/v1/scheduling/tasks/?scope=${scope}`
      ),
  });
  const teamQuery = useQuery({
    queryKey: ["team"],
    queryFn: () => apiRequest<TeamMember[]>("/api/v1/organizations/team/"),
  });
  const mattersQuery = useQuery({
    queryKey: ["matters"],
    queryFn: () => apiRequest<Matter[]>("/api/v1/matters/"),
  });

  const refresh = () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ["tasks"] }),
      queryClient.invalidateQueries({ queryKey: ["calendar"] }),
    ]);

  const createTask = useMutation({
    mutationFn: () =>
      apiRequest<Task>("/api/v1/scheduling/tasks/", {
        method: "POST",
        body: {
          title,
          priority,
          estimated_minutes: estimate,
          due_at: fromLocalInput(dueAt),
          ...(assigneeId ? { assignee_id: assigneeId } : {}),
          ...(matterId ? { matter_id: matterId } : {}),
        },
      }),
    onSuccess: async () => {
      setTitle("");
      setDueAt("");
      setError(null);
      await refresh();
    },
    onError: (mutationError) =>
      setError(
        mutationError instanceof ApiError ? formatApiErrorDetail(mutationError.detail) : t("tasks.failed")
      ),
  });

  const updateTask = useMutation({
    mutationFn: ({ id, body }: { id: string; body: Record<string, unknown> }) =>
      apiRequest<Task>(`/api/v1/scheduling/tasks/${id}/`, { method: "PATCH", body }),
    onSuccess: refresh,
  });
  const removeTask = useMutation({
    mutationFn: (id: string) => apiRequest(`/api/v1/scheduling/tasks/${id}/`, { method: "DELETE" }),
    onSuccess: refresh,
  });
  const autoPlan = useMutation({
    mutationFn: () =>
      apiRequest<{ scheduled: Task[]; at_risk: Task[] }>("/api/v1/scheduling/tasks/auto-plan/", {
        method: "POST",
        body: { days: 5 },
      }),
    onSuccess: async (result) => {
      setPlanMessage({ planned: result.scheduled.length, atRisk: result.at_risk });
      await refresh();
    },
  });

  const now = new Date();
  const tasks = tasksQuery.data ?? [];
  const sorted = [...tasks].sort(
    (a, b) =>
      PRIORITY_RANK[a.priority] - PRIORITY_RANK[b.priority] ||
      (a.due_at ?? "9999").localeCompare(b.due_at ?? "9999")
  );
  const openTasks = scope === "done" ? [] : tasks;
  const overdue = openTasks.filter((task) => groupOf(task, now) === "overdue").length;
  const dueToday = openTasks.filter((task) => groupOf(task, now) === "today").length;
  const estimatedHours = Math.round(openTasks.reduce((sum, task) => sum + task.estimated_minutes, 0) / 6) / 10;

  function renderTask(task: Task) {
    const done = task.status === "DONE";
    const isLate = !done && task.due_at && new Date(task.due_at) < now;
    return (
      <article className={`task-row priority-${task.priority.toLowerCase()}${done ? " done" : ""}`} key={task.id}>
        <button
          aria-label={done ? t("tasks.reopen") : t("tasks.markDone")}
          className="task-check"
          onClick={() => updateTask.mutate({ id: task.id, body: { status: done ? "TODO" : "DONE" } })}
          title={done ? t("tasks.reopen") : t("tasks.markDone")}
          type="button"
        >
          {done ? <CheckCircle2 size={20} aria-hidden="true" /> : <Circle size={20} aria-hidden="true" />}
        </button>
        <div className="task-main">
          <strong>{task.title}</strong>
          <span className="task-meta">
            <span className={`priority-pill ${task.priority.toLowerCase()}`}>
              {t(`priority.${task.priority}` as MessageKey)}
            </span>
            {task.status === "IN_PROGRESS" && (
              <span className="status-pill">{t("status.IN_PROGRESS")}</span>
            )}
            {task.due_at && (
              <span className={isLate ? "task-due late" : "task-due"}>
                <Clock size={12} aria-hidden="true" /> {formatDateTime(task.due_at, language)}
              </span>
            )}
            <span>{task.estimated_minutes} min</span>
            {task.matter_title && <span>· {task.matter_title}</span>}
            {scope === "delegated" && <span>· {task.assignee_name}</span>}
            {task.source === "BOOKING" && <span className="source-pill">{t("tasks.fromBooking")}</span>}
            {task.scheduled_start && (
              <span className="task-blocked">
                <CalendarClock size={12} aria-hidden="true" />{" "}
                {t("tasks.blocked", { when: formatDateTime(task.scheduled_start, language) })}
              </span>
            )}
          </span>
        </div>
        <div className="row-actions">
          {task.status === "TODO" && (
            <button
              className="small-button"
              onClick={() => updateTask.mutate({ id: task.id, body: { status: "IN_PROGRESS" } })}
              type="button"
            >
              {t("tasks.start")}
            </button>
          )}
          {done ? (
            <button
              aria-label={t("tasks.reopen")}
              className="icon-button compact"
              onClick={() => updateTask.mutate({ id: task.id, body: { status: "TODO" } })}
              type="button"
            >
              <Undo2 size={15} aria-hidden="true" />
            </button>
          ) : (
            <button
              aria-label={t("tasks.remove")}
              className="icon-button compact"
              onClick={() => removeTask.mutate(task.id)}
              type="button"
            >
              <Trash2 size={15} aria-hidden="true" />
            </button>
          )}
        </div>
      </article>
    );
  }

  return (
    <>
      <section className="welcome-row">
        <div>
          <p className="eyebrow">{t("tasks.eyebrow")}</p>
          <h1>{t("tasks.title")}</h1>
          <p className="subtle">{t("tasks.subtitle")}</p>
        </div>
        <button className="new-button" disabled={autoPlan.isPending} onClick={() => autoPlan.mutate()} type="button">
          <Sparkles size={16} aria-hidden="true" /> {autoPlan.isPending ? t("tasks.planning") : t("tasks.autoPlan")}
        </button>
      </section>

      {planMessage && (
        <div className={planMessage.atRisk.length > 0 ? "plan-banner warning" : "plan-banner"} role="status">
          <p>
            {planMessage.planned > 0
              ? t("tasks.planned", { count: planMessage.planned })
              : t("tasks.nothingToPlan")}
          </p>
          {planMessage.atRisk.length > 0 && (
            <p>
              <AlertTriangle size={14} aria-hidden="true" /> {t("tasks.atRisk", { count: planMessage.atRisk.length })}{" "}
              {planMessage.atRisk.map((task) => task.title).join(", ")}
            </p>
          )}
        </div>
      )}

      <section className="metric-row" aria-label={t("tasks.title")}>
        <div className="metric">
          <span className="metric-label">{t("tasks.summary.open")}</span>
          <strong>{openTasks.length}</strong>
        </div>
        <div className="metric">
          <span className="metric-label">{t("tasks.summary.overdue")}</span>
          <strong className={overdue > 0 ? "metric-alert" : undefined}>{overdue}</strong>
        </div>
        <div className="metric">
          <span className="metric-label">{t("tasks.summary.today")}</span>
          <strong>{dueToday}</strong>
        </div>
        <div className="metric">
          <span className="metric-label">{t("tasks.summary.hours")}</span>
          <strong>{t("tasks.hours", { hours: estimatedHours })}</strong>
        </div>
      </section>

      <section className="panel task-composer">
        <form
          onSubmit={(event) => {
            event.preventDefault();
            if (title.trim()) createTask.mutate();
          }}
        >
          <div className="composer-main">
            <Plus size={18} aria-hidden="true" />
            <input
              aria-label={t("tasks.quickAdd")}
              className="composer-input"
              onChange={(event) => setTitle(event.target.value)}
              placeholder={t("tasks.quickAdd")}
              value={title}
            />
            <button className="new-button" disabled={!title.trim() || createTask.isPending} type="submit">
              {t("tasks.add")}
            </button>
          </div>
          <div className="composer-options">
            <label>
              <span>{t("tasks.priority")}</span>
              <select className="text-input" onChange={(event) => setPriority(event.target.value as TaskPriority)} value={priority}>
                {PRIORITIES.map((value) => (
                  <option key={value} value={value}>
                    {t(`priority.${value}` as MessageKey)}
                  </option>
                ))}
              </select>
            </label>
            <label>
              <span>{t("tasks.due")}</span>
              <input className="text-input" onChange={(event) => setDueAt(event.target.value)} type="datetime-local" value={dueAt} />
            </label>
            <label>
              <span>{t("tasks.estimate")}</span>
              <input
                className="text-input"
                max={480}
                min={5}
                onChange={(event) => setEstimate(Number(event.target.value) || 30)}
                step={5}
                type="number"
                value={estimate}
              />
            </label>
            <label>
              <span>{t("tasks.assignee")}</span>
              <select className="text-input" onChange={(event) => setAssigneeId(event.target.value)} value={assigneeId}>
                <option value="">{t("tasks.me")}</option>
                {teamQuery.data?.map((member) => (
                  <option key={member.id} value={member.id}>
                    {`${member.first_name} ${member.last_name}`.trim() || member.email}
                  </option>
                ))}
              </select>
            </label>
            <label>
              <span>{t("nav.matters")}</span>
              <select className="text-input" onChange={(event) => setMatterId(event.target.value)} value={matterId}>
                <option value="">—</option>
                {mattersQuery.data?.map((matter) => (
                  <option key={matter.id} value={matter.id}>
                    {matter.matter_number} · {matter.title}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {error && <p className="field-error">{error}</p>}
        </form>
      </section>

      <div className="auth-tabs task-tabs" role="tablist">
        {(["mine", "delegated", "done"] as Scope[]).map((value) => (
          <button
            aria-selected={scope === value}
            className={scope === value ? "auth-tab active" : "auth-tab"}
            key={value}
            onClick={() => setScope(value)}
            role="tab"
            type="button"
          >
            {t(value === "mine" ? "tasks.scopeMine" : value === "delegated" ? "tasks.scopeDelegated" : "tasks.scopeDone")}
          </button>
        ))}
      </div>

      <section className="panel task-board">
        {tasksQuery.isSuccess && tasks.length === 0 && <p className="empty-state">{t("tasks.empty")}</p>}
        {scope === "done"
          ? tasks.map(renderTask)
          : GROUPS.map((group) => {
              const items = sorted.filter((task) => groupOf(task, now) === group);
              if (items.length === 0) return null;
              return (
                <div className="task-group" key={group}>
                  <h3 className={group === "overdue" ? "task-group-title late" : "task-group-title"}>
                    {t(`tasks.group.${group}` as MessageKey)} <span>{items.length}</span>
                  </h3>
                  {items.map(renderTask)}
                </div>
              );
            })}
      </section>
    </>
  );
}
