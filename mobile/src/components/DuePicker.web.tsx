import { useMemo } from "react";
import { StyleSheet, Text, View } from "react-native";

import { duePresets, sameMinute } from "@/lib/due";
import { fmtDate } from "@/lib/format";
import { colors } from "@/lib/theme";
import { Chip } from "./ui";

/** Web preview: presets only (the native picker module has no web build). */
export function DuePicker({ value, onChange }: { value: Date | null; onChange: (d: Date | null) => void }) {
  const presets = useMemo(() => duePresets(), []);
  return (
    <View style={{ gap: 10 }}>
      <View style={styles.chips}>
        <Chip label="None" selected={!value} onPress={() => onChange(null)} />
        {presets.map((p) => (
          <Chip key={p.label} label={p.label} selected={sameMinute(p.date, value)} onPress={() => onChange(p.date)} />
        ))}
      </View>
      <Text style={styles.summary}>{value ? `Due ${fmtDate(value.toISOString())}` : "No due date"}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  summary: { color: colors.muted, fontSize: 13 },
});
