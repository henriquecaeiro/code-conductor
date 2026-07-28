import { Avatar, Box, useTheme } from "@mui/material";
import PersonIcon from "@mui/icons-material/Person";
import SmartToyIcon from "@mui/icons-material/SmartToy";
import SearchIcon from "@mui/icons-material/Search";
import BuildIcon from "@mui/icons-material/Build";
import RateReviewIcon from "@mui/icons-material/RateReview";
import HubIcon from "@mui/icons-material/Hub";
import type { AgentKey } from "@/features/session/agentConfig";
import { getAgent } from "@/features/session/agentConfig";

const ICONS: Record<AgentKey, React.ReactNode> = {
  user: <PersonIcon fontSize="small" />,
  product_owner: <SmartToyIcon fontSize="small" />,
  investigator: <SearchIcon fontSize="small" />,
  implementer: <BuildIcon fontSize="small" />,
  reviewer: <RateReviewIcon fontSize="small" />,
  system: <HubIcon fontSize="small" />,
};

export function AgentAvatar({
  agentKey,
  size = 36,
}: {
  agentKey: AgentKey;
  size?: number;
}) {
  const theme = useTheme();
  const agent = getAgent(agentKey);
  const color = theme.palette.mode === "dark" ? agent.dark : agent.light;

  return (
    <Avatar
      sx={{
        width: size,
        height: size,
        bgcolor: `${color}22`,
        color,
        border: 1,
        borderColor: `${color}44`,
      }}
      aria-hidden
    >
      {ICONS[agentKey]}
    </Avatar>
  );
}

export function AgentBadge({ agentKey }: { agentKey: AgentKey }) {
  const agent = getAgent(agentKey);

  return (
    <Box component="span" sx={{ fontWeight: 600 }}>
      {agent.label}
    </Box>
  );
}
