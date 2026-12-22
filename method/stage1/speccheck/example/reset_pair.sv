// Tiny differential control: same state cycle, only the reset phase differs.
module candidate #(parameter ASYNC = 1) (
  input wire clk, input wire rst_n, output reg [3:0] q
);
  generate
    if (ASYNC) begin
      always @(posedge clk or negedge rst_n)
        if (!rst_n) q <= 0;
        else q <= {~q[0], q[3:1]};
    end else begin
      always @(posedge clk)
        if (!rst_n) q <= 0;
        else q <= {~q[0], q[3:1]};
    end
  endgenerate
endmodule

module bench;
  reg clk = 0;
  reg rst_n = 1;
  wire [3:0] a, b;
  candidate #(1) x(clk,rst_n,a);
  candidate #(0) y(clk,rst_n,b);
  integer n=0, i;
  task tick;
    begin
      #2 clk = 1;
      #1;
      if (a !== b || ^a === 1'bx) $fatal(1,"different after rise");
      n = n+1;
      $display("edge %0d %b %b",n,a,b);
      #2 clk = 0;
    end
  endtask
  initial begin
    #1 rst_n=0;
    tick();
    #1 rst_n=1;
    for(i=0;i<4;i=i+1) tick();
    if (a !== 4'b1111 || b !== 4'b1111) $fatal(1,"bad precondition");
    #1 rst_n=0;
    #1;
    $display("before_rise %b %b",a,b);
    if(a !== 4'b0000 || b !== 4'b1111) $fatal(1,"expected separation");
    tick();
    if (a !== 0 || b !== 0) $fatal(1,"reset failed");
    #1 rst_n=1;
    for(i=0;i<8;i=i+1) tick();
    $display("checked %0d", n);
    $finish;
  end
endmodule
