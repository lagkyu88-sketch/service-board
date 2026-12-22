import { useVideoPlayer, VideoView } from "expo-video";
import { Image, Linking, Pressable, StyleSheet, Text, View } from "react-native";
import { parseVideo } from "@/lib/api";

const styles = StyleSheet.create({
  box: { width: "100%", aspectRatio: 16 / 9, backgroundColor: "#000", borderRadius: 10, overflow: "hidden" },
  center: { position: "absolute", top: 0, left: 0, right: 0, bottom: 0, alignItems: "center", justifyContent: "center" },
  play: { backgroundColor: "rgba(0,0,0,0.6)", color: "#fff", fontSize: 16, fontWeight: "700", paddingHorizontal: 18, paddingVertical: 10, borderRadius: 24 },
});

function FileVideo({ src, title }: { src: string; title: string }) {
  // 녹화 첫 장면은 로딩 화면인 경우가 많아 2초 지점에서 시작합니다.
  const player = useVideoPlayer(src, (p) => { p.currentTime = 2; });
  return (
    <View style={styles.box} accessibilityLabel={`${title} 데모 영상`}>
      <VideoView player={player} style={StyleSheet.absoluteFill} nativeControls contentFit="contain" fullscreenOptions={{ enable: true }} />
    </View>
  );
}

/** mp4/webm은 앱 안에서 재생하고, YouTube·Vimeo는 썸네일을 누르면 앱/브라우저로 엽니다. */
export default function DemoVideo({ url, title }: { url: string; title: string }) {
  const v = parseVideo(url);
  if (v?.kind === "file") return <FileVideo src={v.src} title={title} />;
  return (
    <Pressable style={styles.box} onPress={() => Linking.openURL(url)} accessibilityRole="link" accessibilityLabel={`${title} 데모 영상 열기`}>
      {v?.kind === "youtube" && <Image source={{ uri: v.thumb }} style={StyleSheet.absoluteFill} resizeMode="cover" />}
      <View style={styles.center}><Text style={styles.play}>▶ 데모 영상 보기</Text></View>
    </Pressable>
  );
}
