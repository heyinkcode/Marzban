import {
  Alert, AlertIcon, Badge, Box, Button, Checkbox, Divider, Flex, HStack, Radio,
  RadioGroup, Skeleton, Stack, Text, useToast,
} from "@chakra-ui/react";
import { useDashboard } from "contexts/DashboardContext";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useQuery, useQueryClient } from "react-query";
import { LineAccess, lineAccess, LineMode } from "service/dedicatedAccess";

type Props = {
  username: string; actor: string; busy: boolean;
  lock: (busy: boolean) => void; grants: () => void;
};

export function LineAccessEditor(props: Props) {
  const { t } = useTranslation();
  const key = ["line-access", props.actor, props.username];
  const query = useQuery(key, () => lineAccess(props.username), {
    cacheTime: 0, retry: false, refetchOnWindowFocus: false, refetchOnReconnect: false,
  });
  if (query.isLoading) return <Skeleton h="160px" />;
  if (query.isError || !query.data) return <Stack>
    <Alert status="error"><AlertIcon />{t("dedicated.loadError")}</Alert>
    <Button onClick={() => query.refetch()} isLoading={query.isFetching}>{t("dedicated.refresh")}</Button>
  </Stack>;
  return <Editor key={query.dataUpdatedAt} {...props} current={query.data}
    refreshing={query.isFetching} refresh={() => query.refetch()} />;
}

function Editor({ username, actor, busy, lock, grants, current, refreshing, refresh }: Props & {
  current: LineAccess; refreshing: boolean; refresh: () => void;
}) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const toast = useToast();
  const [mode, setMode] = useState(current.mode);
  const savedIds = new Set(current.line_ids);
  const availableIds = current.lines.filter(
    line => !line.reason && savedIds.has(line.line_id)).map(line => line.line_id);
  const [ids, setIds] = useState(availableIds);
  const [problem, setProblem] = useState("");
  const selected = mode === "selected";
  const choices = selected ? ids : [];
  const listEdited = ids.length !== availableIds.length || ids.some(id => !savedIds.has(id));
  const dirty = mode !== current.mode || (selected && (listEdited || current.unavailable_count > 0));
  const blocked = busy || refreshing || !!problem;
  const save = async () => {
    if (blocked || !dirty || (selected && !ids.length)) return;
    lock(true);
    try {
      const result = await lineAccess(username, { mode, line_ids: choices, expected_revision: current.revision });
      client.setQueryData(["line-access", actor, username], result);
      client.invalidateQueries(["dedicated-user-access", actor, username]);
      useDashboard.getState().refetchUsers();
      toast({ status: result.sync_state === "synced" ? "success" : "warning",
        title: t(result.sync_state === "synced" ? "lines.saved" : "lines.pending") });
    } catch (error: any) {
      // A timeout is ambiguous. Require an explicit read before another write.
      setProblem(error.response?.status === 409 ? "lines.changed" : "lines.unknown");
    } finally {
      lock(false);
    }
  };
  return <Stack spacing={4}>
    <RadioGroup value={mode} onChange={next => setMode(next as LineMode)} isDisabled={blocked} colorScheme="primary">
      <Stack direction={{ base: "column", sm: "row" }} spacing={{ base: 2, sm: 6 }}>
        <Radio value="default"><Text fontSize="sm">{t("lines.default")}</Text></Radio>
        <Radio value="selected"><Text fontSize="sm">{t("lines.selected")}</Text></Radio>
      </Stack>
    </RadioGroup>
    <Text fontSize="sm" color="gray.500">{t(selected ? "lines.selectedHelp" : "lines.defaultHelp")}</Text>
    {selected && (["public", "restricted"] as const).map(section => {
      const items = current.lines.filter(line => (line.kind === "restricted") === (section === "restricted"));
      if (!items.length) return null;
      return <Box key={section}>
        <Text mb={2} fontSize="sm" fontWeight="semibold">{t("lines." + section)}</Text>
        <Stack borderWidth="1px" borderRadius="md" spacing={0} divider={<Divider />}>
          {items.map(line => <Checkbox key={line.line_id} isChecked={ids.includes(line.line_id)}
            colorScheme="primary" minH="44px" px={3} py={2} isDisabled={blocked || !!line.reason}
            onChange={event => setIds(event.target.checked
              ? [...ids, line.line_id] : ids.filter(id => id !== line.line_id))}>
            <Text fontSize="sm" overflowWrap="anywhere">{line.label}</Text>
            <Text fontSize="xs" color="gray.500" overflowWrap="anywhere">
              {line.node_id === null ? t("lines.main") : "#" + line.node_id} · {line.inbound_tag}
              {line.reason && " · " + t("lines." + line.reason)}
            </Text>
          </Checkbox>)}
        </Stack>
      </Box>;
    })}
    {selected && <HStack justify="space-between" flexWrap="wrap">
      <Text fontSize="sm">{t("lines.total", { amount: ids.length })}</Text>
      {!dirty && <Badge colorScheme={current.sync_state === "synced" ? "green" : "orange"}>
        {t("dedicated.sync." + current.sync_state)}
      </Badge>}
    </HStack>}
    {((selected && current.unavailable_count > 0) || (!selected && current.mode === "selected")) &&
      <Alert status="warning" borderRadius="md" fontSize="sm"><AlertIcon />
        {t(selected ? "lines.unavailable" : "lines.reopen")}</Alert>}
    {(problem || current.sync_state !== "synced") &&
      <Alert status="warning" borderRadius="md" fontSize="sm"><AlertIcon />
        {t(problem || "lines.pending")}</Alert>}
    <Divider />
    <Flex justify="space-between" align="center" flexWrap="wrap" gap={2} pb={2}>
      <Button size="sm" variant="link" colorScheme="primary" isDisabled={blocked || listEdited}
        onClick={grants}>{t("lines.manage")}</Button>
      <HStack flexWrap="wrap">
        <Button size="sm" isDisabled={busy} isLoading={refreshing} onClick={refresh}>
          {t("dedicated.refresh")}
        </Button>
        <Button size="sm" colorScheme="primary" isLoading={busy}
          isDisabled={blocked || !dirty || (selected && !ids.length)} onClick={save}>
          {t("lines.save")}
        </Button>
      </HStack>
    </Flex>
  </Stack>;
}
