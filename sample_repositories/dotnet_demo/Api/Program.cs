using Newtonsoft.Json;
var app = WebApplication.CreateBuilder(args).Build();
app.MapGet("/", () => JsonConvert.SerializeObject(new Order(1)));
app.Run();
