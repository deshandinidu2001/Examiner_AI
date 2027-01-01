"use client";

import { useEffect, useState } from "react";
import type { Language, Subject } from "../lib/api";
import { AdminDesk } from "./admin-desk";
import { StaffPortal, type StaffRequest } from "./staff-portal";
import { TuitionDesk } from "./tuition-desk";
import { ClassAssignments } from "./class-assignments";
import { ClassResults } from "./class-report";
import { HomeworkBuilder } from "./class-homework";

function Console({ language, request }: { language: Language; request: StaffRequest }) {
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [error, setError] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    void request("/subjects", { signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error();
      const result: Subject[] = await response.json();
      if (!controller.signal.aborted) setSubjects(result);
    }).catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, [request]);
  return <section className="staff-content">
    <h1>{language === "si" ? "පද්ධති පරිපාලනය" : "Platform console"}</h1>
    {error && <p role="alert">{language === "si" ? "විෂය ලැයිස්තුව ලබාගත නොහැක." : "The subject catalogue couldn’t load."}</p>}
    <AdminDesk language={language} subjects={subjects} request={request}
      onSubject={subject => setSubjects(items => [...items.filter(item => item.id !== subject.id), subject])} />
  </section>;
}

export function OperatorWorkspace() {
  return <StaffPortal role="admin" workspace={Console} />;
}

function TeacherHome({ language, request }: { language: Language; request: StaffRequest }) {
  const [subjects, setSubjects] = useState<Subject[]>([]);
  useEffect(() => {
    const controller = new AbortController();
    void request("/subjects", { signal: controller.signal }).then(async response => {
      if (response.ok && !controller.signal.aborted) setSubjects(await response.json());
    }).catch(() => undefined);
    return () => controller.abort();
  }, [request]);
  return <TuitionDesk language={language} request={request} subjects={subjects} teacher>
    {room => <ClassAssignments key={room.id} room={room} language={language} request={request}
      reports={task => <ClassResults key={task.id} classId={room.id} assignmentId={task.id} language={language} request={request}
        action={mistake => <HomeworkBuilder language={language} request={request} mistake={mistake}
          base={`/classes/${room.id}/assignments/${task.id}/homework`} />} />} />}
  </TuitionDesk>;
}

export function TeacherWorkspace() {
  return <StaffPortal role="teacher" workspace={TeacherHome} />;
}
