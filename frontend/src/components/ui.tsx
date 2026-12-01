import type { ReactNode } from "react";
import { Box, Flex, Heading, Spinner, Text } from "@chakra-ui/react";

export function PageHeader({
  eyebrow,
  title,
  description,
  action,
}: {
  eyebrow?: string;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <Flex as="header" className="page-header" align="center" justify="space-between" gap="4">
      <Box minW="0">{eyebrow && <Text as="p" className="eyebrow">{eyebrow}</Text>}<Heading as="h1">{title}</Heading><Text as="p" className="page-description">{description}</Text></Box>
      {action && <Box className="page-header-action" flexShrink="0">{action}</Box>}
    </Flex>
  );
}

export function Panel({
  title,
  description,
  action,
  children,
  className = "",
}: {
  title: string;
  description?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <Box as="section" className={`panel ${className}`}>
      <Flex className="panel-heading" align="center" justify="space-between" gap="3"><Box minW="0"><Heading as="h2">{title}</Heading>{description && <Text as="p">{description}</Text>}</Box>{action}</Flex>
      {children}
    </Box>
  );
}

export function MetricCard({
  label,
  value,
  helper,
  icon,
}: {
  label: string;
  value: string;
  helper: string;
  icon: string;
}) {
  return (
    <Box as="article" className="metric-card"><Flex className="metric-card-head" align="center" justify="space-between" gap="2"><Text as="span">{label}</Text><Text as="span" className="metric-card-icon" aria-hidden="true">{icon}</Text></Flex><Text as="strong">{value}</Text><Text as="p">{helper}</Text></Box>
  );
}

export function EmptyState({
  icon = "◌",
  title,
  description,
  action,
}: {
  icon?: string;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return <Flex className="empty-state" direction="column" align="center"><Text as="span" className="empty-state-icon" aria-hidden="true">{icon}</Text><Text as="strong">{title}</Text><Text as="p">{description}</Text>{action && <Box className="empty-state-action">{action}</Box>}</Flex>;
}

export function InlineNotice({ tone = "info", children }: { tone?: "info" | "error" | "success"; children: ReactNode }) {
  return <Box className={`inline-notice ${tone}`} role={tone === "error" ? "alert" : "status"}>{children}</Box>;
}

export function LoadingState({ label = "Loading…" }: { label?: string }) {
  return <Flex className="loading-state" align="center" gap="2"><Spinner size="sm" color="brand.500" /><Text as="span">{label}</Text></Flex>;
}

export function StatusTag({ status }: { status: string }) {
  const normalized = status.toLowerCase();
  const tone = normalized === "completed" || normalized === "resolved" ? "success" : normalized === "failed" ? "danger" : normalized === "running" ? "warning" : "neutral";
  return <Text as="span" className={`status-tag ${tone}`}><i />{status.replaceAll("_", " ")}</Text>;
}
