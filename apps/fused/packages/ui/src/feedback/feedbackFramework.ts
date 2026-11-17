import {
  DEFAULT_FEEDBACK_TICKET_FRAMEWORK,
  type KnowLensProvider,
  type FeedbackTicketFramework,
} from "@knowlens/shared";

export function inferFeedbackFrameworkFromAgentProvider(
  _provider: KnowLensProvider | null | undefined,
): FeedbackTicketFramework {
  return DEFAULT_FEEDBACK_TICKET_FRAMEWORK;
}
