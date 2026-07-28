import {
  Card,
  CardContent,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableRow,
  Typography,
  Button,
} from "@mui/material";
import { useTheme } from "@mui/material/styles";
import useMediaQuery from "@mui/material/useMediaQuery";
import { Link as RouterLink } from "react-router-dom";

interface Column<T> {
  id: string;
  header: string;
  cell: (row: T) => React.ReactNode;
  mobileLabel?: string;
}

interface ResponsiveDataViewProps<T> {
  rows: T[];
  columns: Column<T>[];
  keyExtractor: (row: T) => string;
  onRowClick?: (row: T) => void;
  emptyMessage?: string;
}

export function ResponsiveDataView<T>({
  rows,
  columns,
  keyExtractor,
  onRowClick,
  emptyMessage = "Nenhum item",
}: ResponsiveDataViewProps<T>) {
  const theme = useTheme();
  const isMobile = useMediaQuery(theme.breakpoints.down("md"));

  if (rows.length === 0) {
    return (
      <Typography variant="body2" color="text.secondary">
        {emptyMessage}
      </Typography>
    );
  }

  if (isMobile) {
    return (
      <Stack spacing={1}>
        {rows.map((row) => (
          <Card key={keyExtractor(row)} variant="outlined">
            <CardContent>
              <Stack spacing={1}>
                {columns.map((column) => (
                  <Stack key={column.id} direction="row" spacing={1}>
                    <Typography variant="caption" color="text.secondary">
                      {column.mobileLabel ?? column.header}:
                    </Typography>
                    <Typography variant="body2">{column.cell(row)}</Typography>
                  </Stack>
                ))}
                {onRowClick ? (
                  <Button size="small" onClick={() => onRowClick(row)}>
                    Detalhes
                  </Button>
                ) : null}
              </Stack>
            </CardContent>
          </Card>
        ))}
      </Stack>
    );
  }

  return (
    <Table size="small">
      <TableHead>
        <TableRow>
          {columns.map((column) => (
            <TableCell key={column.id}>{column.header}</TableCell>
          ))}
        </TableRow>
      </TableHead>
      <TableBody>
        {rows.map((row) => (
          <TableRow
            key={keyExtractor(row)}
            hover
            onClick={onRowClick ? () => onRowClick(row) : undefined}
            sx={onRowClick ? { cursor: "pointer" } : undefined}
          >
            {columns.map((column) => (
              <TableCell key={column.id}>{column.cell(row)}</TableCell>
            ))}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

export function LinkButton({
  to,
  children,
}: {
  to: string;
  children: React.ReactNode;
}) {
  return (
    <Button component={RouterLink} to={to} size="small">
      {children}
    </Button>
  );
}
