use std::{env, fs};
fn main() -> Result<(),Box<dyn std::error::Error>> {
    let args: Vec<_> = env::args().collect();
    let graph=fs::read_to_string(&args[1])?;
    let request=fs::read_to_string(&args[2])?;
    let router=wayfind_core::Router::new(&graph)?;
    let result=router.route_json(&request)?;
    println!("{}",result);
    Ok(())
}
