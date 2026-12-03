/** @vitest-environment jsdom */
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test } from "vitest";
import Quiz from "./Quiz";
import { quizzes } from "./knowledge-data";

afterEach(cleanup);

const TRACKS = Object.keys(quizzes);

test("provides at least four learning tracks with at least seven questions each", () => {
  expect(TRACKS.length).toBeGreaterThanOrEqual(4);
  for (const track of TRACKS) {
    expect(quizzes[track].length, track).toBeGreaterThanOrEqual(7);
    for (const question of quizzes[track]) {
      expect(question.options.length).toBeGreaterThanOrEqual(3);
      expect(question.correct).toBeGreaterThanOrEqual(0);
      expect(question.correct).toBeLessThan(question.options.length);
      expect(question.explanation.length).toBeGreaterThan(20);
    }
  }
});

test("requires every answer, grades the selected track, and resets on track change", async () => {
  const user = userEvent.setup();
  render(<Quiz />);
  const grade = screen.getByRole("button", { name: "Check all 7 answers" });
  expect(grade.hasAttribute("disabled")).toBe(true);
  for (const question of quizzes["About this Project"]) {
    const card = screen.getByText(question.prompt).closest("article") as HTMLElement;
    await user.click(within(card).getByRole("button", { name: new RegExp(`^${String.fromCharCode(65 + question.correct)}\\b`) }));
  }
  expect(grade.hasAttribute("disabled")).toBe(false);
  await user.click(grade);
  expect(screen.getByRole("status").textContent).toContain("7 / 7 correct");
  await user.click(screen.getByRole("button", { name: "Budget & Packing" }));
  expect(screen.queryByRole("status")).toBeNull();
  expect(screen.getByRole("button", { name: "Check all 7 answers" }).hasAttribute("disabled")).toBe(true);
});

test("does not grant credit for an incorrect answer", async () => {
  const user = userEvent.setup();
  render(<Quiz />);
  await user.click(screen.getByRole("button", { name: "Trust & Adversarial Inputs" }));
  for (const question of quizzes["Trust & Adversarial Inputs"]) {
    const card = screen.getByText(question.prompt).closest("article") as HTMLElement;
    const wrong = question.options.findIndex((_, index) => index !== question.correct);
    await user.click(within(card).getByRole("button", { name: new RegExp(`^${String.fromCharCode(65 + wrong)}\\b`) }));
  }
  await user.click(screen.getByRole("button", { name: "Check all 7 answers" }));
  expect(screen.getByRole("status").textContent).toContain("0 / 7 correct");
});
