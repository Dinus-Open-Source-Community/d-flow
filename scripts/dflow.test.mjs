// Copyright (c) 2026-present Doscom (Dinus Open Source Community) and contributors
// SPDX-License-Identifier: AGPL-3.0-only
// See the LICENSE.txt file for details.

import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { copyFileSync, existsSync, mkdtempSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

function fixture(t) {
  const cwd = mkdtempSync(join(tmpdir(), "dflow-cli-"));
  t.after(() => rmSync(cwd, { recursive: true, force: true }));
  const file = (name) => join(cwd, name);
  const read = (name) => readFileSync(file(name), "utf8");
  copyFileSync(new URL("./dflow.sh", import.meta.url), file("dflow.sh"));
  const stub = (name, body) => writeFileSync(file(name), "#!/usr/bin/env bash\n" + body, { mode: 0o755 });
  stub(
    "docker",
    `echo "$*" >> calls
if [[ "$*" == 'compose up -d' ]]; then exit "\${START_STATUS:-0}"; fi`
  );
  stub(
    "curl",
    `if [[ "$1" == -s ]]; then echo "\${!#}" >> probes; echo 200; exit; fi
if [[ -n "$FAIL_DOWNLOAD" ]]; then exit 1; fi
cp "$MANIFESTS/\${4##*/}" "$6"`
  );
  function run(input, env = {}, args) {
    // util-linux script gives Bash a real terminal for read -p and TTY detection.
    const result = spawnSync(args ? "bash" : "script", args ?? ["-qec", "bash dflow.sh", "/dev/null"], {
      cwd,
      input,
      encoding: "utf8",
      timeout: 5000,
      env: {
        PATH: cwd + ":" + process.env.PATH,
        MANIFESTS: fileURLToPath(new URL("../deployments/compose/", import.meta.url)),
        TERM: "xterm",
        DFLOW_NO_ANIMATION: "1",
        ...env,
      },
    });
    assert.ifError(result.error);
    return result;
  }
  return { run, file, read };
}

test("noninteractive use keeps help and init free of terminal effects", (t) => {
  const { run, read } = fixture(t);
  const help = run("", {}, ["dflow.sh"]);
  assert.match(help.stdout, /Usage/);
  assert.equal(help.stdout.includes("\x1b"), false);
  assert.doesNotMatch(help.stdout, /Action \[/);
  assert.equal(run("", {}, ["dflow.sh", "init"]).status, 0);
  assert.match(read(".env"), /^COMPOSE_PROJECT_NAME=d-flow$/m);
});

test("guided install validates input, keeps existing manifests and can defer startup", (t) => {
  const { run, read, file } = fixture(t);
  writeFileSync(file("docker-compose.yml"), "# custom");
  const result = run("9\n\ninvalid\nhttps://team.example.org/\nn\n\nn\n", { NO_COLOR: "1" });
  assert.equal(result.status, 0, result.stdout);
  assert.match(result.stdout, /by Doscom/);
  assert.equal(result.stdout.includes("\x1b"), false);
  assert.match(result.stdout, /Enter an HTTP/);
  assert.equal(read("docker-compose.yml"), "# custom");
  assert.match(read(".env"), /^APP_URL=https:\/\/team.example.org$/m);
  assert.match(read(".env"), /^SECRET_KEY=[a-z0-9]{50}$/m);
  assert.equal(statSync(file(".env")).mode & 0o777, 0o600);
  assert.doesNotMatch(read("calls"), /compose up/);
  const original = read(".env");
  assert.equal(run("1\n").status, 1);
  assert.equal(read(".env"), original);
});

test("install and subsequent Start probe both web and API", (t) => {
  const { run, read } = fixture(t);
  const install = run("\n\n\n\n\n");
  assert.equal(install.status, 0, install.stdout);
  assert.match(install.stdout, /localhost:8080\/god-mode\//);
  assert.equal(read("probes"), "http://127.0.0.1:8080/\nhttp://127.0.0.1:8080/api/instances/\n");
  const restart = run("\n", { START_STATUS: "1" });
  assert.equal(restart.status, 1);
  assert.match(restart.stdout, /Action \[2\]/);
  assert.match(restart.stdout, /Start failed/);
  assert.doesNotMatch(restart.stdout, /Web and API responded/);
});

test("cancel and download failure leave no initialized deployment", (t) => {
  const { run, file } = fixture(t);
  assert.equal(run("\n\n\nn\n").status, 0);
  assert.equal(existsSync(file("docker-compose.yml")), false);
  assert.equal(run("\n\n\n\n", { FAIL_DOWNLOAD: "1" }).status, 1);
  assert.equal(existsSync(file(".env")), false);
  assert.equal(existsSync(file("docker-compose.yml")), false);
});

test("animated banner uses Doscom blue and exits without touching Docker", (t) => {
  const { run, file } = fixture(t);
  const result = run("0\n", { DFLOW_NO_ANIMATION: "0" });
  assert.equal(result.status, 0);
  assert.ok(result.stdout.includes("\x1b[38;2;10;132;220m"));
  assert.equal(existsSync(file("calls")), false);
});

test("a development checkout cannot start the production stack through the menu", (t) => {
  const { run, file } = fixture(t);
  writeFileSync(file("docker-compose-local.yml"), "");
  writeFileSync(file(".env"), "APP_URL=http://localhost:3000");
  const result = run("\n");
  assert.equal(result.status, 1);
  assert.match(result.stdout, /cd deployments\/compose/);
  assert.equal(existsSync(file("calls")), false);
});

test("HTTPS defaults to an existing proxy, with independent public and upstream ports", (t) => {
  const { run, read } = fixture(t);
  const result = run("\nhttps://team.example.org:8443\n\n65536\n9090\n\n\n");
  assert.equal(result.status, 0, result.stdout);
  assert.match(result.stdout, /Enter a port from 1 to 65535/);
  assert.match(read(".env"), /^APP_URL=https:\/\/team.example.org:8443$/m);
  assert.match(read(".env"), /^APP_PORT=127\.0\.0\.1:9090$/m);
  assert.match(read(".env"), /^NUM_PROXIES=2$/m);
  assert.doesNotMatch(read(".env"), /^(TLS_DOMAIN|COMPOSE_FILE)=/m);
  assert.equal(read("probes"), "http://127.0.0.1:9090/\nhttp://127.0.0.1:9090/api/instances/\n");
});

test("init supports proxy defaults and rejects invalid ports before writing files", (t) => {
  const { run, read, file } = fixture(t);
  const args = ["dflow.sh", "init", "--app-url", "https://flow.example.org", "--reverse-proxy"];
  assert.equal(run("", {}, [...args, "--port", "0"]).status, 1);
  assert.equal(existsSync(file(".env")), false);
  assert.equal(run("", {}, args).status, 0);
  assert.match(read(".env"), /^APP_PORT=127\.0\.0\.1:8080$/m);
  assert.match(read(".env"), /^NUM_PROXIES=2$/m);
});

test("init --local-fs configures filesystem storage without the storage container profile", (t) => {
  const { run, read } = fixture(t);
  const res = run("", {}, ["dflow.sh", "init", "--app-url", "https://flow.example.org", "--local-fs"]);
  assert.equal(res.status, 0, res.stderr);
  assert.match(res.stdout, /Storage\s*:\s*local-fs/);
  assert.match(read(".env"), /^STORAGE_MODE=local-fs$/m);
  assert.match(read(".env"), /^COMPOSE_PROFILES=db,valkey$/m);
  assert.match(read(".env"), /^STORAGE_SECRET_KEY=$/m);
});
