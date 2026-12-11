import { router } from "expo-router";
import { useState } from "react";
import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";

import { DuePicker } from "@/components/DuePicker";
import { Button, ErrorBox } from "@/components/ui";
import { useApi } from "@/lib/settings";
import { colors, radius, space } from "@/lib/theme";

export default function NewTaskScreen() {
  const api = useApi();
  const [title, setTitle] = useState("");
  const [details, setDetails] = useState("");
  const [due, setDue] = useState<Date | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canSubmit = title.trim().length >= 3;

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const task = await api.createTask({
        title: title.trim(),
        description: details.trim() || null,
        due_at: due ? due.toISOString() : null, // UTC with "Z": unambiguous for the server
      });
      router.replace({ pathname: "/task/[id]", params: { id: task.id } });
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };

  return (
    <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <ScrollView contentContainerStyle={styles.body} keyboardShouldPersistTaps="handled">
        <View style={styles.field}>
          <Text style={styles.label}>What do you need to do?</Text>
          <TextInput
            value={title}
            onChangeText={setTitle}
            placeholder="e.g. FM transmitter & receiver lab report"
            placeholderTextColor={colors.muted}
            style={styles.input}
            maxLength={500}
            autoFocus
            returnKeyType="next"
          />
        </View>

        <View style={styles.field}>
          <Text style={styles.label}>Details (optional)</Text>
          <TextInput
            value={details}
            onChangeText={setDetails}
            placeholder="Anything that helps the agent focus: module, format, what you already have"
            placeholderTextColor={colors.muted}
            style={[styles.input, styles.multiline]}
            multiline
            maxLength={5000}
          />
        </View>

        <View style={styles.field}>
          <Text style={styles.label}>Due</Text>
          <DuePicker value={due} onChange={setDue} />
        </View>

        {error ? <ErrorBox message={error} /> : null}

        <Button label={busy ? "Sending to the agent…" : "Add task"} onPress={submit} busy={busy} disabled={!canSubmit} />
        <Text style={styles.hint}>
          The agent starts straight away and does the first part of the work. It usually takes 1–2 minutes.
        </Text>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  body: { padding: space(4), gap: space(5) },
  field: { gap: space(2) },
  label: { fontSize: 14, fontWeight: "600", color: colors.ink },
  input: {
    backgroundColor: colors.panel,
    borderColor: colors.line,
    borderWidth: 1,
    borderRadius: radius - 2,
    paddingHorizontal: 12,
    paddingVertical: 11,
    fontSize: 16,
    color: colors.ink,
  },
  multiline: { minHeight: 96, textAlignVertical: "top" },
  hint: { fontSize: 13, color: colors.muted, textAlign: "center", lineHeight: 19 },
});
