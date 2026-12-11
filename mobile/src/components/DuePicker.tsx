import DateTimePicker, { DateTimePickerAndroid } from "@react-native-community/datetimepicker";
import { useMemo, useState } from "react";
import { Platform, StyleSheet, Text, View } from "react-native";

import { duePresets, sameMinute } from "@/lib/due";
import { fmtDate } from "@/lib/format";
import { colors } from "@/lib/theme";
import { Chip } from "./ui";

interface Props {
  value: Date | null;
  onChange: (d: Date | null) => void;
}

/** Presets for speed, plus the system date/time picker for anything else. */
export function DuePicker({ value, onChange }: Props) {
  const presets = useMemo(() => duePresets(), []);
  const [showIOS, setShowIOS] = useState(false);
  const isCustom = !!value && !presets.some((p) => sameMinute(p.date, value));

  const pickCustom = () => {
    const start = value ?? presets[1].date;
    if (Platform.OS === "android") {
      // Android shows two dialogs: pick the day, then the time.
      DateTimePickerAndroid.open({
        value: start,
        mode: "date",
        minimumDate: new Date(),
        onValueChange: (_e, day) => {
          DateTimePickerAndroid.open({
            value: day,
            mode: "time",
            is24Hour: true,
            onValueChange: (_e2, time) => onChange(time),
          });
        },
      });
    } else {
      if (!value) onChange(start);
      setShowIOS((s) => !s);
    }
  };

  return (
    <View style={{ gap: 10 }}>
      <View style={styles.chips}>
        <Chip label="None" selected={!value} onPress={() => { onChange(null); setShowIOS(false); }} />
        {presets.map((p) => (
          <Chip key={p.label} label={p.label} selected={sameMinute(p.date, value)} onPress={() => { onChange(p.date); setShowIOS(false); }} />
        ))}
        <Chip label={isCustom ? "Custom ✓" : "Pick date & time…"} selected={isCustom} onPress={pickCustom} />
      </View>
      {Platform.OS === "ios" && showIOS && value ? (
        <DateTimePicker
          value={value}
          mode="datetime"
          display="inline"
          minimumDate={new Date()}
          onValueChange={(_e, d) => onChange(d)}
        />
      ) : null}
      <Text style={styles.summary}>{value ? `Due ${fmtDate(value.toISOString())}` : "No due date"}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  summary: { color: colors.muted, fontSize: 13 },
});
