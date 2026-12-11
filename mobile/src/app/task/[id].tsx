import AsyncStorage from "@react-native-async-storage/async-storage";
import { router, Stack, useFocusEffect, useLocalSearchParams } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, Linking, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { DocumentView } from "@/components/DocumentView";
import { Button, Centered, Chip, confirm, ErrorBox, notify, OverduePill, Pill, Section, StatusPill } from "@/components/ui";
import { fmtDate, fmtMinutes, fmtNumber, hostname, isOverdue, relative } from "@/lib/format";
import { useSettings } from "@/lib/settings";
import { colors, radius, space } from "@/lib/theme";
import { isActive, type Artifact, type TaskDetail } from "@/lib/types";
import { usePolling } from "@/lib/usePolling";

type Tab = "overview" | "draft";

export default function TaskScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { api, settings } = useSettings();
  const insets = useSafeAreaInsets();
  const [task, setTask] = useState<TaskDetail | null>(null);
  const [artifacts, setArtifacts] = useState<Artifact[]>([]);
  const [version, setVersion] = useState<number | null>(null);
  const [tab, setTab] = useState<Tab>("overview");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [t, arts] = await Promise.all([api.getTask(id), api.listArtifacts(id)]);
      setTask(t);
      setArtifacts(arts);
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [api, id]);

  useFocusEffect(
    useCallback(() => {
      load();
    }, [load]),
  );
  usePolling(load, !!task && isActive(task.status));

  if (!task) {
    return (
      <Centered>
        {error ? <ErrorBox message={error} /> : <ActivityIndicator color={colors.accent} />}
      </Centered>
    );
  }

  const art = (version && artifacts.find((a) => a.version === version)) || task.artifact;
  const working = isActive(task.status);

  return (
    <View style={{ flex: 1 }}>
      <Stack.Screen options={{ title: task.task_type ? capitalise(task.task_type) : "Task" }} />

      <View style={styles.header}>
        <Text style={styles.title}>{task.title}</Text>
        <View style={styles.pills}>
          <StatusPill status={task.status} />
          {isOverdue(task) ? <OverduePill /> : null}
          {task.estimated_total_minutes ? <Pill label={`~${fmtMinutes(task.estimated_total_minutes)}`} /> : null}
        </View>
        <Text style={styles.meta}>
          {task.due_at ? `Due ${fmtDate(task.due_at)} · ${relative(task.due_at)}` : "No due date"}
        </Text>
        {art ? (
          <View style={styles.tabs}>
            <TabButton label="Overview" active={tab === "overview"} onPress={() => setTab("overview")} />
            <TabButton label="Draft" active={tab === "draft"} onPress={() => setTab("draft")} />
          </View>
        ) : null}
      </View>

      {art && tab === "draft" ? (
        <DocumentView url={api.draftUrl(task.id, art.version)} serverUrl={settings.serverUrl} />
      ) : (
        <ScrollView contentContainerStyle={[styles.body, { paddingBottom: space(10) + insets.bottom }]}>
          {error ? <ErrorBox message={error} /> : null}

          {working ? (
            <Section>
              <View style={styles.working}>
                <ActivityIndicator color={colors.info} />
                <View style={{ flex: 1 }}>
                  <Text style={styles.workingTitle}>
                    {task.status === "generating" ? "The agent is working on this." : "Queued for the agent."}
                  </Text>
                  <Text style={styles.small}>This screen updates by itself. Usually 1–2 minutes.</Text>
                </View>
              </View>
            </Section>
          ) : null}

          {task.status === "failed" ? (
            <ErrorBox message={`The agent couldn't finish this task.\n\n${task.last_error ?? "Unknown error"}`} />
          ) : null}

          {task.description ? (
            <Section title="Your notes">
              <Text style={styles.text}>{task.description}</Text>
            </Section>
          ) : null}

          {art ? (
            <>
              <View style={styles.summary}>
                <Text style={styles.sectionLabel}>What the agent did</Text>
                <Text style={styles.text}>{art.summary}</Text>
                <Pressable onPress={() => setTab("draft")} accessibilityRole="button">
                  <Text style={styles.link}>Read the draft →</Text>
                </Pressable>
              </View>
              <Checklist taskId={task.id} artifact={art} />
              {art.open_questions.length ? (
                <Section title="Questions for you">
                  {art.open_questions.map((q, i) => (
                    <Text key={i} style={[styles.text, i > 0 && { marginTop: space(2) }]}>
                      •  {q}
                    </Text>
                  ))}
                </Section>
              ) : null}
              {art.sources.length ? (
                <Section title="Sources">
                  {art.sources.map((s, i) => (
                    <Pressable key={s.url} onPress={() => Linking.openURL(s.url)} style={i > 0 && { marginTop: space(3) }}>
                      <Text style={styles.sourceTitle}>
                        {i + 1}. {s.title || s.url}
                      </Text>
                      <Text style={styles.small}>{hostname(s.url)}</Text>
                    </Pressable>
                  ))}
                </Section>
              ) : null}
            </>
          ) : null}

          {!working ? <Regenerate taskId={task.id} hasDraft={!!art} onDone={load} /> : null}

          {art ? (
            <Section title="Details">
              {artifacts.length > 1 ? (
                <View style={[styles.pills, { marginBottom: space(3) }]}>
                  {[...artifacts].reverse().map((a) => (
                    <Chip key={a.version} label={`Version ${a.version}`} selected={a.version === art.version} onPress={() => setVersion(a.version)} />
                  ))}
                </View>
              ) : null}
              <Stat label="Version" value={String(art.version)} />
              <Stat label="Model" value={art.model} />
              <Stat label="Tokens in / out" value={`${fmtNumber(art.input_tokens)} / ${fmtNumber(art.output_tokens)}`} />
              <Stat label="Web searches" value={String(art.web_searches)} />
              <Stat label="Generated" value={fmtDate(art.created_at)} />
            </Section>
          ) : null}

          <Button
            kind="danger"
            label="Delete task"
            onPress={async () => {
              if (!(await confirm("Delete this task?", "This removes the task and every version of its draft.", "Delete"))) return;
              try {
                await api.deleteTask(task.id);
                router.back();
              } catch (e) {
                notify("Couldn't delete", (e as Error).message);
              }
            }}
          />
        </ScrollView>
      )}
    </View>
  );
}

function TabButton({ label, active, onPress }: { label: string; active: boolean; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="tab" accessibilityState={{ selected: active }} onPress={onPress} style={[styles.tab, active && styles.tabActive]}>
      <Text style={[styles.tabText, active && styles.tabTextActive]}>{label}</Text>
    </Pressable>
  );
}

/** "Start here" steps. Ticks are saved on this phone only (no backend for them yet). */
function Checklist({ taskId, artifact }: { taskId: string; artifact: Artifact }) {
  const key = `aegis:done:${taskId}:v${artifact.version}`;
  const [done, setDone] = useState<number[]>([]);

  useEffect(() => {
    AsyncStorage.getItem(key)
      .then((raw) => setDone(raw ? JSON.parse(raw) : []))
      .catch(() => setDone([]));
  }, [key]);

  const toggle = (i: number) => {
    const next = done.includes(i) ? done.filter((x) => x !== i) : [...done, i];
    setDone(next);
    AsyncStorage.setItem(key, JSON.stringify(next)).catch(() => {});
  };

  return (
    <Section title={`Start here · ${done.length}/${artifact.next_actions.length} done`}>
      {artifact.next_actions.map((a, i) => {
        const checked = done.includes(i);
        return (
          <Pressable
            key={i}
            accessibilityRole="checkbox"
            accessibilityState={{ checked }}
            onPress={() => toggle(i)}
            style={[styles.checkRow, i > 0 && styles.checkRowBorder]}
          >
            <View style={[styles.box, checked && styles.boxChecked]}>{checked ? <Text style={styles.tick}>✓</Text> : null}</View>
            <Text style={[styles.text, { flex: 1 }, checked && styles.doneText]}>{a.action}</Text>
            {a.estimated_minutes ? <Text style={styles.small}>{a.estimated_minutes} min</Text> : null}
          </Pressable>
        );
      })}
    </Section>
  );
}

function Regenerate({ taskId, hasDraft, onDone }: { taskId: string; hasDraft: boolean; onDone: () => void }) {
  const api = useSettings().api;
  const [feedback, setFeedback] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <Section title={hasDraft ? "Not quite right?" : "Try again"}>
      <TextInput
        value={feedback}
        onChangeText={setFeedback}
        placeholder="Optional: what should change? e.g. focus on the superheterodyne stages"
        placeholderTextColor={colors.muted}
        multiline
        style={styles.input}
      />
      <Button
        kind="secondary"
        label={hasDraft ? "Regenerate" : "Try again"}
        busy={busy}
        style={{ marginTop: space(3) }}
        onPress={async () => {
          setBusy(true);
          try {
            await api.regenerate(taskId, feedback.trim() || null);
            setFeedback("");
            onDone();
          } catch (e) {
            notify("Couldn't regenerate", (e as Error).message);
          } finally {
            setBusy(false);
          }
        }}
      />
    </Section>
  );
}

const Stat = ({ label, value }: { label: string; value: string }) => (
  <View style={styles.stat}>
    <Text style={styles.small}>{label}</Text>
    <Text style={[styles.small, { color: colors.ink }]}>{value}</Text>
  </View>
);

const capitalise = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

const styles = StyleSheet.create({
  header: {
    backgroundColor: colors.panel,
    paddingHorizontal: space(4),
    paddingTop: space(1),
    gap: space(2),
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: colors.line,
  },
  title: { fontSize: 20, fontWeight: "700", color: colors.ink, lineHeight: 26 },
  pills: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
  meta: { fontSize: 13, color: colors.muted, marginBottom: space(2) },
  tabs: { flexDirection: "row", gap: space(5) },
  tab: { paddingVertical: space(2.5), borderBottomWidth: 2, borderBottomColor: "transparent" },
  tabActive: { borderBottomColor: colors.accent },
  tabText: { fontSize: 15, fontWeight: "600", color: colors.muted },
  tabTextActive: { color: colors.accent },
  body: { padding: space(4), gap: space(3) },
  working: { flexDirection: "row", alignItems: "center", gap: space(3) },
  workingTitle: { fontSize: 15, fontWeight: "600", color: colors.ink },
  summary: { backgroundColor: colors.accentSoft, borderColor: "#CFE0D8", borderWidth: 1, borderRadius: radius, padding: space(4), gap: space(2) },
  sectionLabel: { fontSize: 12, fontWeight: "600", letterSpacing: 0.6, textTransform: "uppercase", color: colors.muted },
  text: { fontSize: 15, lineHeight: 22, color: colors.ink },
  small: { fontSize: 13, color: colors.muted },
  link: { color: colors.accent, fontWeight: "600", fontSize: 15 },
  sourceTitle: { fontSize: 15, color: colors.accent, lineHeight: 21 },
  checkRow: { flexDirection: "row", alignItems: "flex-start", gap: space(3), paddingVertical: space(2.5) },
  checkRowBorder: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.line },
  box: { width: 22, height: 22, borderRadius: 6, borderWidth: 1.5, borderColor: colors.accent, alignItems: "center", justifyContent: "center", marginTop: 1 },
  boxChecked: { backgroundColor: colors.accent },
  tick: { color: "#fff", fontSize: 14, fontWeight: "700", lineHeight: 16 },
  doneText: { color: colors.muted, textDecorationLine: "line-through" },
  input: {
    backgroundColor: colors.panel,
    borderColor: colors.line,
    borderWidth: 1,
    borderRadius: radius - 2,
    padding: 12,
    minHeight: 70,
    fontSize: 15,
    color: colors.ink,
    textAlignVertical: "top",
  },
  stat: { flexDirection: "row", justifyContent: "space-between", paddingVertical: 3 },
});
