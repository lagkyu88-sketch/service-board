import { Pressable, Text, type StyleProp, type ViewStyle } from "react-native";
import { ui } from "@/lib/theme";

export default function Button({ title, onPress, primary, danger, disabled, style }: {
  title: string; onPress: () => void; primary?: boolean; danger?: boolean; disabled?: boolean; style?: StyleProp<ViewStyle>;
}) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={title} onPress={onPress} disabled={disabled}
      style={({ pressed }) => [ui.btn, primary && ui.btnPrimary, (pressed || disabled) && { opacity: 0.6 }, style]}>
      <Text style={[ui.btnText, primary && ui.btnTextPrimary, danger && { color: "#d6336c" }]}>{title}</Text>
    </Pressable>
  );
}
