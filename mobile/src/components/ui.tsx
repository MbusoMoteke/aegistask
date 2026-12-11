import type { ReactNode } from "react";
import {
  ActivityIndicator,
  Alert,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  View,
  type StyleProp,
  type ViewStyle,
} from "react-native";

import { STATUS_LABEL } from "@/lib/format";
import { colors, radius, space } from "@/lib/theme";
import type { TaskStatus } from "@/lib/types";

const STATUS_COLORS: Record<TaskStatus, [string, string]> = {
  initializing: [colors.info, colors.infoBg],
  generating: [colors.info, colors.infoBg],
  ready_for_user: [colors.ok, colors.okBg],
  failed: [colors.bad, colors.badBg],
};

export function Pill({ label, fg = colors.muted, bg = colors.chip }: { label: string; fg?: string; bg?: string }) {
  return (
    <View style={[styles.pill, { backgroundColor: bg }]}>
      <Text style={[styles.pillText, { color: fg }]}>{label}</Text>
    </View>
  );
}

export function StatusPill({ status }: { status: TaskStatus }) {
  const [fg, bg] = STATUS_COLORS[status];
  return <Pill label={STATUS_LABEL[status]} fg={fg} bg={bg} />;
}

export const OverduePill = () => <Pill label="Overdue" fg={colors.warn} bg={colors.warnBg} />;

export function Section({ title, children, style }: { title?: string; children: ReactNode; style?: StyleProp<ViewStyle> }) {
  return (
    <View style={[styles.section, style]}>
      {title ? <Text style={styles.sectionTitle}>{title}</Text> : null}
      {children}
    </View>
  );
}

type ButtonKind = "primary" | "secondary" | "danger";

export function Button({
  label,
  onPress,
  kind = "primary",
  busy = false,
  disabled = false,
  style,
}: {
  label: string;
  onPress: () => void;
  kind?: ButtonKind;
  busy?: boolean;
  disabled?: boolean;
  style?: StyleProp<ViewStyle>;
}) {
  const filled = kind === "primary";
  const tint = kind === "danger" ? colors.bad : colors.accent;
  return (
    <Pressable
      accessibilityRole="button"
      onPress={onPress}
      disabled={disabled || busy}
      style={({ pressed }) => [
        styles.button,
        { borderColor: tint, backgroundColor: filled ? tint : colors.panel },
        (disabled || busy) && { opacity: 0.55 },
        pressed && { opacity: 0.8 },
        style,
      ]}
    >
      {busy ? <ActivityIndicator color={filled ? "#fff" : tint} style={{ marginRight: 8 }} /> : null}
      <Text style={[styles.buttonText, { color: filled ? "#fff" : tint }]}>{label}</Text>
    </Pressable>
  );
}

export function Chip({ label, selected, onPress }: { label: string; selected?: boolean; onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ selected }}
      onPress={onPress}
      style={[styles.chip, selected && { backgroundColor: colors.accent, borderColor: colors.accent }]}
    >
      <Text style={[styles.chipText, selected && { color: "#fff" }]}>{label}</Text>
    </Pressable>
  );
}

export function ErrorBox({ message, action }: { message: string; action?: ReactNode }) {
  return (
    <View style={styles.error}>
      <Text style={styles.errorText}>{message}</Text>
      {action}
    </View>
  );
}

export function Centered({ children }: { children: ReactNode }) {
  return <View style={styles.centered}>{children}</View>;
}

/** Yes/no confirmation that also works in the web preview (Alert buttons are native-only). */
export function confirm(title: string, message: string, okLabel = "OK"): Promise<boolean> {
  if (Platform.OS === "web") return Promise.resolve(window.confirm(`${title}\n\n${message}`));
  return new Promise((resolve) =>
    Alert.alert(title, message, [
      { text: "Cancel", style: "cancel", onPress: () => resolve(false) },
      { text: okLabel, style: "destructive", onPress: () => resolve(true) },
    ]),
  );
}

export function notify(title: string, message: string) {
  if (Platform.OS === "web") window.alert(`${title}\n\n${message}`);
  else Alert.alert(title, message);
}

export const styles = StyleSheet.create({
  pill: { alignSelf: "flex-start", borderRadius: 99, paddingHorizontal: 9, paddingVertical: 2 },
  pillText: { fontSize: 12, fontWeight: "600" },
  section: {
    backgroundColor: colors.panel,
    borderColor: colors.line,
    borderWidth: StyleSheet.hairlineWidth,
    borderRadius: radius,
    padding: space(4),
  },
  sectionTitle: {
    fontSize: 12,
    fontWeight: "600",
    letterSpacing: 0.6,
    textTransform: "uppercase",
    color: colors.muted,
    marginBottom: space(2.5),
  },
  button: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    borderWidth: 1,
    borderRadius: 8,
    paddingVertical: 11,
    paddingHorizontal: 16,
  },
  buttonText: { fontSize: 15, fontWeight: "600" },
  chip: {
    borderWidth: 1,
    borderColor: colors.line,
    backgroundColor: colors.panel,
    borderRadius: 99,
    paddingHorizontal: 12,
    paddingVertical: 7,
  },
  chipText: { fontSize: 14, color: colors.ink },
  error: { backgroundColor: colors.badBg, borderRadius: radius, padding: space(3.5), gap: space(3) },
  errorText: { color: colors.bad, fontSize: 14, lineHeight: 20 },
  centered: { flex: 1, alignItems: "center", justifyContent: "center", padding: space(6), gap: space(3) },
});
