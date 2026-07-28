import {
  Box,
  Drawer,
  IconButton,
  List,
  ListItemButton,
  ListItemText,
  Typography,
  useMediaQuery,
} from "@mui/material";
import MenuIcon from "@mui/icons-material/Menu";
import DarkModeIcon from "@mui/icons-material/DarkMode";
import LightModeIcon from "@mui/icons-material/LightMode";
import { useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { labels } from "@/labels/pt";
import { useThemeMode } from "@/app/theme/ThemeProvider";
import { figmaTokens } from "@/app/theme/figmaTokens";
import { CodeConductorLogo } from "@/components/figma/CodeConductorLogo";
import { StatusDot } from "@/components/figma/StatusDot";
import { useReadiness } from "@/features/system/hooks";

const DRAWER_WIDTH = figmaTokens.sidebarWidth;

type NavItem = {
  to: string;
  label: string;
  isActive: (pathname: string, search: string) => boolean;
};

const navItems: NavItem[] = [
  {
    to: "/",
    label: labels.nav.dashboard,
    isActive: (pathname) => pathname === "/",
  },
  {
    to: "/runs",
    label: labels.nav.runs,
    isActive: (pathname, search) =>
      pathname.startsWith("/runs") &&
      pathname !== "/runs/new" &&
      !search.includes("status=running"),
  },
  {
    to: "/approvals",
    label: labels.nav.approvals,
    isActive: (pathname) => pathname.startsWith("/approvals"),
  },
  {
    to: "/runs?status=running",
    label: "Atividade",
    isActive: (pathname, search) =>
      pathname === "/runs" && search.includes("status=running"),
  },
  {
    to: "/system",
    label: labels.nav.system,
    isActive: (pathname) => pathname.startsWith("/system"),
  },
];

function SidebarConnection() {
  const readiness = useReadiness();
  const online = readiness.data?.providers?.filter((p) => p.authenticated).length ?? 0;
  const total = readiness.data?.providers?.length ?? 0;

  return (
    <Box
      sx={{
        mx: 2,
        mb: 2,
        p: 2,
        borderRadius: `${figmaTokens.radiusLg}px`,
        bgcolor: figmaTokens.connection,
      }}
    >
      <Box sx={{ display: "flex", alignItems: "center", gap: 1, mb: 0.5 }}>
        <StatusDot tone="green" />
        <Typography
          sx={{ color: figmaTokens.successText, fontWeight: 600, fontSize: "0.75rem" }}
        >
          Agents connected
        </Typography>
      </Box>
      <Typography variant="caption" sx={{ color: figmaTokens.textSecondary }}>
        {total > 0 ? `${online} providers online` : "Checking providers…"}
      </Typography>
    </Box>
  );
}

function NavList({ onNavigate }: { onNavigate?: () => void }) {
  const location = useLocation();

  return (
    <List component="nav" aria-label="Navegação principal" sx={{ px: 2, py: 1 }}>
      {navItems.map((item) => {
        const selected = item.isActive(location.pathname, location.search);

        return (
          <ListItemButton
            key={item.to}
            component={NavLink}
            to={item.to}
            selected={selected}
            onClick={onNavigate}
            sx={{
              borderRadius: `${figmaTokens.radiusMd}px`,
              mb: 0.5,
              py: 1,
              color: selected ? figmaTokens.textPrimary : figmaTokens.textSecondary,
              bgcolor: selected ? figmaTokens.sidebarActive : "transparent",
              "&.Mui-selected": {
                bgcolor: figmaTokens.sidebarActive,
                color: figmaTokens.textPrimary,
              },
              "&.Mui-selected:hover": {
                bgcolor: figmaTokens.sidebarActive,
              },
            }}
          >
            <StatusDot tone={selected ? "purple" : "muted"} />
            <ListItemText
              primary={item.label}
              slotProps={{
                primary: {
                  sx: {
                    ml: 1.5,
                    fontSize: "0.8125rem",
                    fontWeight: selected ? 600 : 400,
                  },
                },
              }}
            />
          </ListItemButton>
        );
      })}
    </List>
  );
}

function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  const { resolvedMode, setMode } = useThemeMode();

  return (
    <Box
      sx={{
        height: "100%",
        display: "flex",
        flexDirection: "column",
        bgcolor: figmaTokens.sidebar,
      }}
    >
      <Box sx={{ px: 2, pt: 3, pb: 2 }}>
        <Box sx={{ display: "flex", alignItems: "center", gap: 1.5, mb: 0.5 }}>
          <CodeConductorLogo />
          <Typography
            sx={{
              color: figmaTokens.textPrimary,
              fontWeight: 700,
              fontSize: "1.1875rem",
            }}
          >
            {labels.appName}
          </Typography>
        </Box>
        <Typography
          sx={{
            color: figmaTokens.textSecondary,
            fontWeight: 600,
            fontSize: "0.5625rem",
            letterSpacing: "0.06em",
          }}
        >
          MULTI-AGENT CONTROL ROOM
        </Typography>
      </Box>
      <NavList onNavigate={onNavigate} />
      <Box sx={{ flexGrow: 1 }} />
      <SidebarConnection />
      <Box sx={{ px: 2, pb: 2 }}>
        <IconButton
          aria-label={
            resolvedMode === "dark" ? labels.common.themeLight : labels.common.themeDark
          }
          onClick={() => setMode(resolvedMode === "dark" ? "light" : "dark")}
          sx={{ color: figmaTokens.textSecondary }}
        >
          {resolvedMode === "dark" ? <LightModeIcon /> : <DarkModeIcon />}
        </IconButton>
      </Box>
    </Box>
  );
}

export function AppShell() {
  const isMobile = useMediaQuery("(max-width:1023px)");
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <Box sx={{ display: "flex", minHeight: "100vh", bgcolor: figmaTokens.canvas }}>
      {isMobile ? (
        <>
          <Box
            sx={{
              position: "fixed",
              top: 0,
              left: 0,
              right: 0,
              zIndex: (t) => t.zIndex.drawer + 1,
              px: 2,
              py: 1,
              bgcolor: figmaTokens.sidebar,
              borderBottom: 1,
              borderColor: figmaTokens.border,
              display: "flex",
              alignItems: "center",
              gap: 1,
            }}
          >
            <IconButton
              aria-label="Abrir menu"
              onClick={() => setMobileOpen(true)}
              sx={{ color: figmaTokens.textPrimary }}
            >
              <MenuIcon />
            </IconButton>
            <CodeConductorLogo />
            <Typography sx={{ color: figmaTokens.textPrimary, fontWeight: 700 }}>
              {labels.appName}
            </Typography>
          </Box>
          <Drawer
            variant="temporary"
            open={mobileOpen}
            onClose={() => setMobileOpen(false)}
            ModalProps={{ keepMounted: true }}
            slotProps={{
              paper: {
                sx: { width: DRAWER_WIDTH, bgcolor: figmaTokens.sidebar },
              },
            }}
          >
            <SidebarContent onNavigate={() => setMobileOpen(false)} />
          </Drawer>
        </>
      ) : (
        <Box
          component="nav"
          aria-label="Menu lateral"
          sx={{
            width: DRAWER_WIDTH,
            flexShrink: 0,
            borderRight: 1,
            borderColor: figmaTokens.border,
          }}
        >
          <SidebarContent />
        </Box>
      )}
      <Box
        component="main"
        sx={{
          flexGrow: 1,
          minWidth: 0,
          p: { xs: 2, md: 3 },
          pt: { xs: 8, md: 3 },
        }}
      >
        <Outlet />
      </Box>
    </Box>
  );
}
