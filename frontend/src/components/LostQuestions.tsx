// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 Zuhal Karadavut

import type { Comparison } from "../types";

/** The questions the baseline answered correctly and the candidate did not, both answers side by side. */
export function LostQuestions({ comparison }: { comparison: Comparison }) {
  const { baseline, candidate, lost_questions: questions } = comparison;
  if (questions.length === 0) {
    return <p>{candidate} lost no question that {baseline} answered correctly.</p>;
  }
  return (
    <table className="lost">
      <caption>
        {questions.length} questions {baseline} answered correctly and {candidate} did not
      </caption>
      <thead>
        <tr>
          <th scope="col">Question</th>
          <th scope="col">Database</th>
          <th scope="col">{baseline} (correct)</th>
          <th scope="col">{candidate} (wrong)</th>
        </tr>
      </thead>
      <tbody>
        {questions.map((question) => (
          <tr key={question.index}>
            <th scope="row">{question.index}</th>
            <td>{question.db_id}</td>
            <td>
              <code>{question.baseline.sql || "(no SQL)"}</code>
            </td>
            <td>
              <code>{question.candidate.sql || "(no SQL)"}</code>
              {question.candidate.note && <p className="note">{question.candidate.note}</p>}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
