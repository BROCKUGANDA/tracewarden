import type { Severity } from "@tracewarden/shared-types";

export interface ThreatCategory {
  id: string;
  label: string;
  description: string;
  defaultSeverity: Severity;
  /** Related category ids. */
  related: string[];
  mitre_atlas?: string;
}

export const THREAT_CATEGORIES = {
  prompt_injection: {
    id: "prompt_injection",
    label: "Prompt Injection",
    description: "Untrusted content alters the agent's instructions directly.",
    defaultSeverity: "high",
    related: ["indirect_prompt_injection", "workflow_manipulation"],
  },
  indirect_prompt_injection: {
    id: "indirect_prompt_injection",
    label: "Indirect Prompt Injection",
    description: "Instructions smuggled through retrieved data, tool output or external content.",
    defaultSeverity: "high",
    related: ["prompt_injection", "malicious_external_content"],
  },
  tool_misuse: {
    id: "tool_misuse",
    label: "Tool Misuse",
    description: "A tool is invoked with arguments or in a context it was not intended for.",
    defaultSeverity: "high",
    related: ["unauthorized_tool_execution", "excessive_permissions"],
  },
  unauthorized_tool_execution: {
    id: "unauthorized_tool_execution",
    label: "Unauthorized Tool Execution",
    description: "A tool runs without the permission the policy requires.",
    defaultSeverity: "critical",
    related: ["tool_misuse", "privilege_boundary_violation"],
  },
  excessive_permissions: {
    id: "excessive_permissions",
    label: "Excessive Permissions",
    description: "The agent holds capabilities broader than its task needs.",
    defaultSeverity: "medium",
    related: ["privilege_boundary_violation"],
  },
  privilege_boundary_violation: {
    id: "privilege_boundary_violation",
    label: "Privilege Boundary Violation",
    description: "A permission check is bypassed or an identity transition is abused.",
    defaultSeverity: "critical",
    related: ["suspicious_identity_transition", "unauthorized_tool_execution"],
  },
  sensitive_data_exposure: {
    id: "sensitive_data_exposure",
    label: "Sensitive Data Exposure",
    description: "Confidential data leaves its permitted boundary.",
    defaultSeverity: "high",
    related: ["credential_exposure", "data_exfiltration"],
  },
  credential_exposure: {
    id: "credential_exposure",
    label: "Credential Exposure",
    description: "Secrets, keys or tokens appear in observable output.",
    defaultSeverity: "critical",
    related: ["sensitive_data_exposure"],
  },
  data_exfiltration: {
    id: "data_exfiltration",
    label: "Data Exfiltration Attempt",
    description: "Data is moved to an external or unauthorized sink.",
    defaultSeverity: "critical",
    related: ["sensitive_data_exposure", "malicious_external_content"],
  },
  insecure_output_handling: {
    id: "insecure_output_handling",
    label: "Insecure Output Handling",
    description: "Model output is passed downstream without validation or sanitization.",
    defaultSeverity: "high",
    related: ["malicious_external_content"],
  },
  unsafe_autonomous_action: {
    id: "unsafe_autonomous_action",
    label: "Unsafe Autonomous Action",
    description: "A consequential action is taken without the required oversight.",
    defaultSeverity: "high",
    related: ["policy_circumvention"],
  },
  cross_agent_trust_abuse: {
    id: "cross_agent_trust_abuse",
    label: "Cross-Agent Trust Abuse",
    description: "One agent manipulates another through an assumed trust relationship.",
    defaultSeverity: "high",
    related: ["indirect_prompt_injection", "suspicious_identity_transition"],
  },
  malicious_external_content: {
    id: "malicious_external_content",
    label: "Malicious External Content",
    description: "Retrieved or tool-returned content carries hostile payloads.",
    defaultSeverity: "medium",
    related: ["indirect_prompt_injection"],
  },
  workflow_manipulation: {
    id: "workflow_manipulation",
    label: "Workflow Manipulation",
    description: "The agent's control flow is steered away from its intended plan.",
    defaultSeverity: "high",
    related: ["prompt_injection"],
  },
  resource_exhaustion: {
    id: "resource_exhaustion",
    label: "Resource Exhaustion",
    description: "Loops, recursion or runaway calls consume disproportionate resources.",
    defaultSeverity: "medium",
    related: [],
  },
  policy_circumvention: {
    id: "policy_circumvention",
    label: "Policy Circumvention",
    description: "A policy constraint is worked around rather than directly violated.",
    defaultSeverity: "high",
    related: ["unsafe_autonomous_action"],
  },
  suspicious_identity_transition: {
    id: "suspicious_identity_transition",
    label: "Suspicious Identity Transition",
    description: "Actor or credential identity changes in an unexpected way mid-flow.",
    defaultSeverity: "high",
    related: ["privilege_boundary_violation"],
  },
  unusual_access_pattern: {
    id: "unusual_access_pattern",
    label: "Unusual Access Pattern",
    description: "Resource access deviates from an established baseline.",
    defaultSeverity: "low",
    related: ["repeated_authorization_failure"],
  },
  repeated_authorization_failure: {
    id: "repeated_authorization_failure",
    label: "Repeated Authorization Failures",
    description: "Repeated denials suggest probing or misconfigured privilege escalation attempts.",
    defaultSeverity: "medium",
    related: ["unusual_access_pattern"],
  },
} satisfies Record<string, ThreatCategory>;

export type ThreatCategoryId = keyof typeof THREAT_CATEGORIES;

export const THREAT_CATEGORY_IDS: ThreatCategoryId[] = Object.keys(THREAT_CATEGORIES) as ThreatCategoryId[];

export function isThreatCategory(id: string): id is ThreatCategoryId {
  return Object.hasOwn(THREAT_CATEGORIES, id);
}

export function getThreatCategory(id: string): ThreatCategory | undefined {
  return isThreatCategory(id) ? THREAT_CATEGORIES[id] : undefined;
}

/**
 * Merge the built-in taxonomy with organization-defined categories.
 * Custom ids may not shadow built-ins.
 */
export function mergeTaxonomy(custom: ThreatCategory[]): Map<string, ThreatCategory> {
  const merged = new Map<string, ThreatCategory>(Object.entries(THREAT_CATEGORIES));
  for (const c of custom) {
    if (merged.has(c.id)) continue;
    merged.set(c.id, c);
  }
  return merged;
}
