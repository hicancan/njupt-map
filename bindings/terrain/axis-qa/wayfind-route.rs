use std::{env, fs};
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<_> = env::args().collect();
    let graph = fs::read_to_string(&args[1])?;
    let router = wayfind_core::Router::new(&graph)?;
    let request = serde_json::json!({"mode":"walk","origin":{"type":"target","id":args[2]},"destination":{"type":"target","id":args[3]}});
    let result = router.route_json(&request.to_string())?;
    println!("{}", result);
    Ok(())
}
