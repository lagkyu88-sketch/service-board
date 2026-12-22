import { useLocalSearchParams } from "expo-router";
import PostForm from "@/components/PostForm";

export default function EditPostScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <PostForm editId={id} />;
}
