import { router, Stack } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { Pressable, Text } from "react-native";
import { SafeAreaProvider } from "react-native-safe-area-context";

import { SettingsProvider } from "@/lib/settings";
import { colors } from "@/lib/theme";

export default function RootLayout() {
  return (
    <SafeAreaProvider>
      <SettingsProvider>
        <StatusBar style="dark" />
        <Stack
          screenOptions={{
            headerStyle: { backgroundColor: colors.panel },
            headerTintColor: colors.accent,
            headerTitleStyle: { color: colors.ink, fontWeight: "700" },
            contentStyle: { backgroundColor: colors.bg },
            headerShadowVisible: false,
          }}
        >
          <Stack.Screen
            name="index"
            options={{
              title: "AegisTask",
              headerRight: () => (
                <Pressable accessibilityRole="button" accessibilityLabel="Settings" hitSlop={12} style={{ paddingHorizontal: 8 }} onPress={() => router.push("/settings")}>
                  <Text style={{ color: colors.accent, fontSize: 15, fontWeight: "600" }}>Settings</Text>
                </Pressable>
              ),
            }}
          />
          <Stack.Screen name="new" options={{ title: "New task", presentation: "modal" }} />
          <Stack.Screen name="task/[id]" options={{ title: "Task" }} />
          <Stack.Screen name="settings" options={{ title: "Settings", presentation: "modal" }} />
        </Stack>
      </SettingsProvider>
    </SafeAreaProvider>
  );
}
