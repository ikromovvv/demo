import { ProEvents } from "@/components/ProEvents";

export default async function EventPage({params}:{params:Promise<{event:string}>}) {
  const {event}=await params;
  return <ProEvents key={event} id={event}/>;
}
