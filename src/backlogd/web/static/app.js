(function () {
  function ensureRefreshState(root) {
    if (!root.__backlogdRefreshState) {
      root.__backlogdRefreshState = {
        dashboardSummaryKeys: [],
        boardTicketKeys: [],
      };
    }
    return root.__backlogdRefreshState;
  }

  function isNewKey(previousKeys, key) {
    return Boolean(key) && Array.isArray(previousKeys) && previousKeys.length > 0 && !previousKeys.includes(key);
  }

  function markInserted(node, inserted) {
    if (!node) return;
    node.classList.toggle("refresh-insert", Boolean(inserted));
  }

  function summaryKey(summary) {
    return summary && summary.project ? summary.project.name : "";
  }

  function ticketKey(stage, ticket) {
    return `${stage}|${ticket && ticket.filename ? ticket.filename : ""}`;
  }

  function text(node, value) {
    if (!node) return;
    node.textContent = value || "";
  }

  function setHidden(node, hidden) {
    if (!node) return;
    node.hidden = hidden;
  }

  function buildActionForm(action, label) {
    const form = document.createElement("form");
    form.method = "post";
    form.action = action;
    const button = document.createElement("button");
    button.type = "submit";
    button.textContent = label;
    form.appendChild(button);
    return form;
  }

  function renderDashboard(root, payload) {
    const state = ensureRefreshState(root);
    const metricsNode = root.querySelector('[data-role="dashboard-metrics"]');
    if (metricsNode && payload.metrics) {
      metricsNode.innerHTML = "";
      const entries = [
        ["projects", payload.metrics.project_count],
        ["valid projects", payload.metrics.valid_project_count],
        ["invalid projects", payload.metrics.invalid_project_count],
        ["tickets", payload.metrics.total_ticket_count],
        ["ready", payload.metrics.total_ready_count],
        ["gate", payload.metrics.total_gate_count],
        ["invalid tickets", payload.metrics.total_invalid_ticket_count],
      ];
      for (const [label, value] of entries) {
        const span = document.createElement("span");
        span.textContent = `${label}: ${value}`;
        metricsNode.appendChild(span);
      }
    }

    const summariesNode = root.querySelector('[data-role="dashboard-summaries"]');
    const summaryTemplate = root.querySelector("#dashboard-summary-template");
    if (summariesNode && summaryTemplate && Array.isArray(payload.summaries)) {
      summariesNode.innerHTML = "";
      const nextSummaryKeys = payload.summaries.map(summaryKey);
      for (const summary of payload.summaries) {
        const fragment = summaryTemplate.content.cloneNode(true);
        const item = fragment.querySelector("li");
        markInserted(item, isNewKey(state.dashboardSummaryKeys, summaryKey(summary)));
        text(fragment.querySelector('[data-role="project-name"]'), summary.project.name);
        const badge = fragment.querySelector('[data-role="project-badge"]');
        if (badge) {
          badge.textContent = summary.project.is_valid ? "valid" : "invalid";
          badge.className = `badge ${summary.project.is_valid ? "badge--ok" : "badge--danger"}`;
        }
        text(
          fragment.querySelector('[data-role="management-path"]'),
          `Management: ${summary.project.management_path}`
        );
        text(fragment.querySelector('[data-role="config-path"]'), `Config: ${summary.project.config_path}`);
        const projectRootNode = fragment.querySelector('[data-role="project-root"]');
        if (summary.project.project_root) {
          text(projectRootNode, `Project root: ${summary.project.project_root}`);
          projectRootNode.hidden = false;
        } else {
          projectRootNode.hidden = true;
        }
        const summaryCounts = fragment.querySelector('[data-role="summary-counts"]');
        if (summaryCounts) {
          const entries = [
            `Total tickets: ${summary.total_tickets}`,
            `Ready count: ${summary.ready_count}`,
            `Gate count: ${summary.gate_count}`,
            `Invalid tickets: ${summary.invalid_ticket_count}`,
            `Oldest backlog age (days): ${
              summary.oldest_backlog_age_days === null ? "n/a" : summary.oldest_backlog_age_days
            }`,
          ];
          for (const entry of entries) {
            const span = document.createElement("span");
            span.textContent = entry;
            summaryCounts.appendChild(span);
          }
        }
        const stageCounts = fragment.querySelector('[data-role="stage-counts"]');
        if (stageCounts) {
          for (const [stage, count] of Object.entries(summary.stage_counts || {})) {
            const span = document.createElement("span");
            span.textContent = `${stage}: ${count}`;
            stageCounts.appendChild(span);
          }
        }
        const errorNode = fragment.querySelector('[data-role="project-error"]');
        if (summary.project.error) {
          text(errorNode, `Error: ${summary.project.error}`);
          errorNode.hidden = false;
        } else {
          errorNode.hidden = true;
        }
        const alertsNode = fragment.querySelector('[data-role="summary-alerts"]');
        if (summary.alerts && summary.alerts.length > 0) {
          alertsNode.innerHTML = "";
          for (const alert of summary.alerts) {
            const div = document.createElement("div");
            div.textContent = `Alert: ${alert}`;
            alertsNode.appendChild(div);
          }
          alertsNode.hidden = false;
        } else {
          alertsNode.hidden = true;
        }
        summariesNode.appendChild(fragment);
      }
      state.dashboardSummaryKeys = nextSummaryKeys;
    }

    if (payload.autonomy) {
      text(root.querySelector('[data-role="autonomy-current-status"]'), payload.autonomy.status);
      text(root.querySelector('[data-role="autonomy-current-reason"]'), payload.autonomy.reason);
      text(root.querySelector('[data-role="autonomy-active-run"]'), payload.autonomy.active_run_id || "n/a");
      text(root.querySelector('[data-role="autonomy-active-ticket"]'), payload.autonomy.active_ticket_id || "n/a");
    }
  }

  function renderBoard(root, payload) {
    const state = ensureRefreshState(root);
    const columnsNode = root.querySelector('[data-role="board-columns"]');
    const columnTemplate = root.querySelector("#board-column-template");
    const cardTemplate = root.querySelector("#board-card-template");
    if (!columnsNode || !columnTemplate || !cardTemplate || !Array.isArray(payload.columns)) {
      return;
    }

    columnsNode.innerHTML = "";
    const nextTicketKeys = [];
    payload.columns.forEach((column, index) => {
      const fragment = columnTemplate.content.cloneNode(true);
      const article = fragment.querySelector("article");
      if (article) {
        article.classList.add(`stage-panel--${column.stage}`);
      }
      text(fragment.querySelector('[data-role="stage-index"]'), `Stage ${index + 1}`);
      text(fragment.querySelector('[data-role="stage-name"]'), column.stage);
      text(fragment.querySelector('[data-role="stage-count"]'), `${column.tickets.length} tickets`);
      const cardList = fragment.querySelector('[data-role="card-list"]');
      const empty = fragment.querySelector('[data-role="empty-column"]');

      if (column.tickets.length === 0) {
        setHidden(cardList, true);
        setHidden(empty, false);
      } else {
        setHidden(cardList, false);
        setHidden(empty, true);
        for (const ticket of column.tickets) {
          const cardFragment = cardTemplate.content.cloneNode(true);
          const card = cardFragment.querySelector("li");
          const key = ticketKey(column.stage, ticket);
          nextTicketKeys.push(key);
          markInserted(card, isNewKey(state.boardTicketKeys, key));
          text(cardFragment.querySelector('[data-role="ticket-filename"]'), ticket.filename);
          const link = cardFragment.querySelector('[data-role="ticket-link"]');
          if (link) {
            link.textContent = ticket.title;
            link.href = `/tickets/${column.stage}/${ticket.filename}`;
          }
          const meta = cardFragment.querySelector('[data-role="ticket-meta"]');
          const metaEntries = [
            ticket.metadata && ticket.metadata.priority ? `priority ${ticket.metadata.priority}` : null,
            ticket.metadata && ticket.metadata.severity ? `severity ${ticket.metadata.severity}` : null,
            ticket.metadata && ticket.metadata.type ? `type ${ticket.metadata.type}` : null,
          ].filter(Boolean);
          if (meta) {
            meta.innerHTML = "";
            if (metaEntries.length === 0) {
              meta.hidden = true;
            } else {
              meta.hidden = false;
              for (const entry of metaEntries) {
                const span = document.createElement("span");
                span.textContent = entry;
                meta.appendChild(span);
              }
            }
          }
          const tags = cardFragment.querySelector('[data-role="ticket-tags"]');
          if (tags) {
            tags.innerHTML = "";
            const labels = ticket.metadata && Array.isArray(ticket.metadata.labels) ? ticket.metadata.labels : [];
            const refinementRequired =
              ticket.metadata && ticket.metadata["refinement-required"] === "true";
            if (labels.length === 0) {
              tags.hidden = !refinementRequired;
            } else {
              tags.hidden = false;
              for (const label of labels) {
                const span = document.createElement("span");
                span.textContent = label;
                tags.appendChild(span);
              }
            }
            if (refinementRequired) {
              tags.hidden = false;
              const span = document.createElement("span");
              span.textContent = "refinement";
              tags.appendChild(span);
            }
            const automationStatus = ticket.metadata ? ticket.metadata["automation-status"] : null;
            if (automationStatus) {
              tags.hidden = false;
              const span = document.createElement("span");
              span.textContent = automationStatus;
              tags.appendChild(span);
            }
          }
          const blocked = cardFragment.querySelector('[data-role="ticket-blocked"]');
          if (blocked) {
            if (ticket.blocked && ticket.blocker_reason) {
              blocked.textContent = `Blocked: ${ticket.blocker_reason}`;
              blocked.hidden = false;
            } else {
              blocked.hidden = true;
            }
          }
          const invalid = cardFragment.querySelector('[data-role="ticket-invalid"]');
          if (invalid) {
            if (ticket.invalid_reason) {
              invalid.textContent = `Issue: ${ticket.invalid_category || "ticket-problem"}. ${ticket.invalid_reason}`;
              invalid.hidden = false;
            } else {
              invalid.hidden = true;
            }
          }
          const actions = cardFragment.querySelector('[data-role="ticket-actions"]');
          if (actions) {
            actions.innerHTML = "";
            const refinementRequired =
              ticket.metadata && ticket.metadata["refinement-required"] === "true";
            const solveQueued = ticket.metadata && ticket.metadata["solve-request-queued"] === "true";
            const refineQueued = ticket.metadata && ticket.metadata["refine-request-queued"] === "true";
            if (column.stage === "draft") {
              actions.appendChild(buildActionForm(`/tickets/draft/${ticket.filename}/intake`, "Intake"));
            } else if (["backlog", "sprint"].includes(column.stage)) {
              if (!solveQueued && !refinementRequired) {
                actions.appendChild(buildActionForm(`/tickets/${column.stage}/${ticket.filename}/solve`, "Solve"));
              }
              if (!refinementRequired && !refineQueued) {
                actions.appendChild(buildActionForm(`/tickets/${column.stage}/${ticket.filename}/refine`, "Refining"));
              }
            }
          }
          text(cardFragment.querySelector('[data-role="ticket-path"]'), ticket.path);
          cardList.appendChild(cardFragment);
        }
      }

      columnsNode.appendChild(fragment);
    });
    state.boardTicketKeys = nextTicketKeys;
  }

  async function refreshRoot(root) {
    const endpoint = root.dataset.refreshEndpoint;
    if (!endpoint) return;
    const response = await fetch(endpoint, { headers: { Accept: "application/json" } });
    if (!response.ok) return;
    const payload = await response.json();
    if (root.id === "dashboard-refresh-root") {
      renderDashboard(root, payload);
    } else if (root.id === "board-refresh-root") {
      renderBoard(root, payload);
    }
  }

  function bootRefresh(root) {
    const intervalMs = Number(root.dataset.refreshIntervalMs || "5000");
    window.setInterval(() => {
      refreshRoot(root).catch(() => {});
    }, intervalMs);
  }

  function renderInitialPayload(root) {
    if (root.id !== "board-refresh-root") return;
    const payloadNode = document.querySelector("#board-initial-payload");
    if (!payloadNode || !payloadNode.textContent) return;
    try {
      renderBoard(root, JSON.parse(payloadNode.textContent));
    } catch {
      return;
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("[data-refresh-endpoint]").forEach((root) => {
      renderInitialPayload(root);
      bootRefresh(root);
    });
  });
})();
