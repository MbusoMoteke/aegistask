import { router, useFocusEffect } from "expo-router";
import { useCallback, useState } from "react";
import { ActivityIndicator, FlatList, Pressable, RefreshControl, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { Button, Centered, ErrorBox, OverduePill, Pill, StatusPill } from "@/components/ui";
import { fmtDate, fmtMinutes, isOverdue, relative } from "@/lib/format";
import { useSettings } from "@/lib/settings";
import { colors, radius, space } from "@/lib/theme";
import { isActive, type Task } from "@/lib/types";
import { usePolling } from "@/lib/usePolling";

export default function TaskListScreen() {
  const { api, loaded } = useSettings();
  const insets = useSafeAreaInsets();
  const [tasks, setTasks] = useState<Task[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try {
      setTasks(await api.listTasks());
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [api]);

  // Reload whenever the screen comes back into view (after adding or deleting a task).
  useFocusEffect(
    useCallback(() => {
      if (loaded) load();
    }, [loaded, load]),
  );
  usePolling(load, !!tasks?.some((t) => isActive(t.status)));

  const onRefresh = async () => {
    setRefreshing(true);
    await load();
    setRefreshing(false);
  };

  if (!tasks && !error) {
    return (
      <Centered>
        <ActivityIndicator color={colors.accent} />
      </Centered>
    );
  }

  return (
    <View style={{ flex: 1 }}>
      <FlatList
        data={tasks ?? []}
        keyExtractor={(t) => t.id}
        contentContainerStyle={{ padding: space(4), gap: space(3), paddingBottom: 110 + insets.bottom }}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={colors.accent} />}
        ListHeaderComponent={
          error ? (
            <ErrorBox
              message={error}
              action={<Button kind="secondary" label="Open settings" onPress={() => router.push("/settings")} />}
            />
          ) : undefined
        }
        ListEmptyComponent={
          !error ? (
            <View style={styles.empty}>
              <Text style={styles.emptyTitle}>No tasks yet</Text>
              <Text style={styles.emptyText}>
                {"Add something you've been putting off. The agent will do the first step before you open it."}
              </Text>
            </View>
          ) : undefined
        }
        renderItem={({ item }) => <TaskCard task={item} />}
      />
      <Pressable
        accessibilityRole="button"
        accessibilityLabel="New task"
        onPress={() => router.push("/new")}
        style={({ pressed }) => [styles.fab, { bottom: space(6) + insets.bottom }, pressed && { opacity: 0.85 }]}
      >
        <Text style={styles.fabText}>＋ New task</Text>
      </Pressable>
    </View>
  );
}

function TaskCard({ task }: { task: Task }) {
  const overdue = isOverdue(task);
  return (
    <Pressable
      accessibilityRole="button"
      onPress={() => router.push({ pathname: "/task/[id]", params: { id: task.id } })}
      style={({ pressed }) => [styles.card, pressed && { backgroundColor: "#FAF9F6" }]}
    >
      <Text style={styles.cardTitle} numberOfLines={2}>
        {task.title}
      </Text>
      <View style={styles.pills}>
        <StatusPill status={task.status} />
        {overdue ? <OverduePill /> : null}
        {task.task_type ? <Pill label={task.task_type} /> : null}
      </View>
      <Text style={[styles.meta, overdue && { color: colors.warn }]}>
        {task.due_at ? `Due ${fmtDate(task.due_at)} · ${relative(task.due_at)}` : "No due date"}
        {task.estimated_total_minutes ? `  ·  ~${fmtMinutes(task.estimated_total_minutes)}` : ""}
      </Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: colors.panel,
    borderRadius: radius,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: colors.line,
    padding: space(4),
    gap: space(2),
  },
  cardTitle: { fontSize: 16, fontWeight: "600", color: colors.ink, lineHeight: 22 },
  pills: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
  meta: { fontSize: 13, color: colors.muted },
  empty: { alignItems: "center", paddingVertical: space(16), paddingHorizontal: space(6), gap: space(2) },
  emptyTitle: { fontSize: 17, fontWeight: "600", color: colors.ink },
  emptyText: { fontSize: 14, color: colors.muted, textAlign: "center", lineHeight: 20 },
  fab: {
    position: "absolute",
    right: space(5),
    backgroundColor: colors.accent,
    borderRadius: 99,
    paddingHorizontal: space(5),
    paddingVertical: space(3.5),
    shadowColor: "#000",
    shadowOpacity: 0.18,
    shadowRadius: 8,
    shadowOffset: { width: 0, height: 3 },
    elevation: 4,
  },
  fabText: { color: "#fff", fontSize: 16, fontWeight: "700" },
});
