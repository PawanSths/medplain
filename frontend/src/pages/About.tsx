import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button, ButtonLink, Card, Choice, ErrorNote, Note, PageTitle } from "../components/ui";
import { usePrefs, useSetPrefs, useStatus, useT } from "../lib/app";
import type { Lang } from "../lib/schemas";
import { LANGUAGE } from "../lib/wording";

const CAN = ["Explain medical words and health topics in everyday language", "Read a laboratory report and show the results next to the ranges printed in it", "Explain what each test measures, with links to the source", "Answer questions about results you have checked"];
const CANNOT = ["Tell you whether you are healthy or have a disease", "Recommend a treatment or a change to your medicines", "Replace a doctor, nurse or pharmacist", "Read every report perfectly, so you check the results first"];

export function CanAndCannot() {
  const t = useT();
  return (
    <div className="grid gap-x-10 gap-y-6 md:grid-cols-2">
      {([["What MedPlain can do", CAN], ["What MedPlain cannot do", CANNOT]] as const).map(([h, items]) => (
        <section key={h}><h2 className="mb-2">{t(h)}</h2><ul className="list-disc space-y-1.5 pl-5">{items.map((i) => <li key={i}>{i}</li>)}</ul></section>
      ))}
    </div>
  );
}

export function Welcome() {
  const { data } = usePrefs();
  const save = useSetPrefs();
  const go = useNavigate();
  const [language, setLanguage] = useState<Lang>(data?.language ?? "en");
  const finish = () => save.mutate({ onboarded: true, language }, { onSuccess: () => void go("/") });
  return (
    <main className="mx-auto max-w-4xl space-y-8 px-5 py-10 sm:py-16">
      <header>
        <p className="mb-3 flex items-center gap-2.5 text-xl font-bold text-brand-dark"><img src="/icon.svg" alt="" className="size-9" />MedPlain</p>
        <h1 className="max-w-2xl text-4xl">Understand your health information, without medical jargon.</h1>
      </header>
      <CanAndCannot />
      <Card>
        <h2 className="mb-2">Your information stays here</h2>
        <p>Reports are read and stored on this computer. MedPlain does not send them anywhere unless you turn on an online AI service and agree after seeing what will be sent. You can delete everything at any time.</p>
      </Card>
      <Choice label="Which language should explanations use?" value={language} options={LANGUAGE} onChange={setLanguage} />
      {language !== "en" && <p className="text-soft">Nepali explanations have not been checked by medical translators. The English medical word is always shown too.</p>}
      <ErrorNote error={save.error} />
      <Button onClick={finish} busy={save.isPending}>Start using MedPlain</Button>
    </main>
  );
}

export function About() {
  const { data } = useStatus();
  return (
    <div className="max-w-4xl space-y-6">
      <PageTitle>About and safety</PageTitle>
      <Note tone="check"><strong>In an emergency, do not use MedPlain.</strong> Contact your local emergency service or go to the nearest hospital.</Note>
      <CanAndCannot />
      <Card className="space-y-3">
        <h2>How explanations are made</h2>
        <p>The numbers come from your report, after you check them. The comparison uses only the range printed in your report. MedPlain never adds a range of its own, because ranges differ between laboratories and people.</p>
        <p>The meanings come from a small dictionary written for MedPlain from MedlinePlus pages. Each one links to its source. The wording has not been reviewed by a clinician.</p>
        <p>If you set up an AI model, its text is labelled. Automatic checks block invented numbers, diagnoses and treatment advice, but they cannot catch every mistake.</p>
      </Card>
      <Card className="space-y-3">
        <h2>Known limits</h2>
        <ul className="list-disc space-y-1.5 pl-5">
          <li>Blurry scans, handwriting and unusual tables can be read incorrectly. Compare every result with the original.</li>
          <li>Only common blood tests have explanations. Other results are shown without one.</li>
          <li>Nepali text has not been checked by medical translators.</li>
          <li>MedPlain has not been tested in a clinical study and is not a medical device.</li>
        </ul>
      </Card>
      <p className="text-soft">Health topic information: courtesy of MedlinePlus from the National Library of Medicine. Medicine labels: openFDA. Neither organization endorses MedPlain. {data && `Version ${data.version}.`}</p>
    </div>
  );
}

export const NotFound = () => (
  <div className="space-y-4"><PageTitle lead="The address may be wrong, or the item was deleted.">We could not find that page</PageTitle><ButtonLink to="/">Go to the home page</ButtonLink></div>
);
