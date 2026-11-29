//! Private configuration belongs to the Console user, never a worker harness.
use crate::{Args, browser_auth};
use clap::Subcommand;
use eyre::{Result, bail, eyre};
use reqwest::Method;
use serde_json::{Value, json};

#[derive(Debug, Subcommand)]
pub(crate) enum ServerCommand {
    /// Save a private HTTPS endpoint; this does not authenticate or publish tools.
    Add {
        name: String,
        #[arg(long)]
        url: String,
    },
    /// List your private registrations from Console, not the worker configuration.
    List,
    /// Change a private registration by its pmr_ ID.
    Edit {
        id: String,
        #[arg(long)]
        name: Option<String>,
        #[arg(long)]
        url: Option<String>,
    },
    /// Remove a registration, not a provider account or credential.
    Remove {
        id: String,
        #[arg(long)]
        yes: bool,
    },
}

fn validate_name(name: &str) -> Result<()> {
    if name.trim().is_empty() || name.chars().count() > 100 || name.chars().any(char::is_control) {
        bail!("server name must contain 1–100 characters without control characters")
    }
    Ok(())
}

fn validate_url(value: &str) -> Result<()> {
    let url = reqwest::Url::parse(value).map_err(|_| eyre!("invalid server URL"))?;
    if value.len() > 2048
        || url.scheme() != "https"
        || url.host_str().is_none()
        || !url.username().is_empty()
        || url.password().is_some()
        || url.query().is_some()
        || url.fragment().is_some()
    {
        bail!("server URL requires HTTPS without credentials, query or fragment")
    }
    Ok(())
}

fn record_path(id: &str) -> Result<String> {
    if !id.strip_prefix("pmr_").is_some_and(|suffix| {
        !suffix.is_empty()
            && suffix.len() <= 64
            && suffix.bytes().all(|c| c.is_ascii_alphanumeric())
    }) {
        bail!("expected a private registration pmr_ ID from centaur integrations servers list")
    }
    Ok(format!("mcp/registrations/{id}"))
}

pub(crate) async fn run(command: &ServerCommand, config: &Value, args: &Args) -> Result<()> {
    if !browser_auth::selected(config, args) {
        bail!(
            "private MCP management requires centaur login --server <Console HTTPS URL>; machine and operator identities are not accepted"
        )
    }
    let (method, path, body) = match command {
        ServerCommand::Add { name, url } => {
            validate_name(name)?;
            validate_url(url)?;
            (
                Method::POST,
                "mcp/registrations".to_owned(),
                Some(json!({"data":{"name":name,"url":url}})),
            )
        }
        ServerCommand::Edit { id, name, url } => {
            let path = record_path(id)?;
            let mut data = json!({});
            if let Some(name) = name {
                validate_name(name)?;
                data["name"] = json!(name);
            }
            if let Some(url) = url {
                validate_url(url)?;
                data["url"] = json!(url);
            }
            if name.is_none() && url.is_none() {
                bail!("specify --name or --url")
            }
            (Method::PATCH, path, Some(json!({"data":data})))
        }
        ServerCommand::Remove { id, yes } => {
            if !yes {
                bail!("remove deletes this registration only; confirm with --yes")
            }
            (Method::DELETE, record_path(id)?, None)
        }
        ServerCommand::List => {
            let mut items = Vec::new();
            for page in 1..=1000u64 {
                let value = browser_auth::console_request(
                    config,
                    args,
                    Method::GET,
                    &format!("mcp/registrations?limit=20&page={page}"),
                    None,
                )
                .await?;
                let rows = value["data"]
                    .as_array()
                    .ok_or_else(|| eyre!("invalid private server listing"))?;
                let total_pages = value["meta"]["total_pages"]
                    .as_u64()
                    .ok_or_else(|| eyre!("invalid private server pagination"))?;
                if value["meta"]["page"].as_u64() != Some(page) || total_pages > 1000 {
                    bail!("invalid or excessive private server pagination")
                }
                items.extend(rows.iter().cloned());
                if page >= total_pages {
                    println!("{}", json!({"data":items}));
                    return Ok(());
                }
            }
            bail!("private server listing was incomplete")
        }
    };
    let value = browser_auth::console_request(config, args, method, &path, body.as_ref()).await?;
    println!("{value}");
    if matches!(
        command,
        ServerCommand::Add { .. } | ServerCommand::Edit { .. }
    ) {
        eprintln!(
            "Saved in Console → Integrations. Configuration only: not connected; tools are not published."
        );
    }
    Ok(())
}
